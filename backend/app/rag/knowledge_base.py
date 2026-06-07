"""Self-building RAG knowledge base.

ChromaDB persistent vector store using its built-in local embedding function
(all-MiniLM-L6-v2 via ONNX — no API key). The store starts EMPTY and accumulates
only real PartSelect data the agent found live via web_search:

- structured part records the model emitted through show_part_card (upserted by PS number)
- the model's grounded answers, tagged with the user query and source URLs
- search-result titles/URLs

Repeat queries are then answered from retrieval (fast, cheap) with web_search as the
live fallback. Swapping Chroma for a hosted vector DB, or the embedding function for
Voyage/OpenAI, only touches this module.
"""
import hashlib
import logging
import threading
from datetime import datetime, timezone
from typing import Any

import chromadb

from ..config import KB_MAX_DISTANCE, KB_STALE_AFTER_DAYS, KB_TTL_DAYS

logger = logging.getLogger(__name__)

_MIN_ANSWER_CHARS = 200

# Kinds that carry real semantic content worth ranking in retrieval. Bare
# search-result link docs (kind="search_result") are kept as cheap provenance but
# excluded from default search so they don't dilute part/answer ranking.
_SEARCHABLE_KINDS = ["part", "answer"]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:32]


class KnowledgeBase:
    def __init__(self, persist_dir: str):
        self._client = chromadb.PersistentClient(path=persist_dir)
        self._collection = self._client.get_or_create_collection(
            name="partselect_knowledge",
            metadata={"hnsw:space": "cosine"},
        )
        # Writes come from concurrent /api/chat turns running in FastAPI's threadpool,
        # all sharing this one client — serialize them so upserts/deletes don't race.
        self._lock = threading.Lock()
        # Lightweight cache-effectiveness counters, surfaced on /health.
        self.searches = 0
        self.hits = 0
        self.misses = 0
        self.ingests = 0
        # Warm up the embedding model (first call downloads ~80MB ONNX weights)
        # so the first user turn isn't slowed by it.
        try:
            self._collection.query(query_texts=["warmup"], n_results=1)
        except Exception:
            logger.exception("KB warmup failed (non-fatal)")

    # ------------------------------------------------------------------ query

    def search(
        self,
        query: str,
        k: int = 5,
        max_distance: float = KB_MAX_DISTANCE,
    ) -> list[dict[str, Any]]:
        """Semantic search over part/answer docs, dropping anything beyond
        max_distance (cosine) so a near-miss returns nothing rather than junk."""
        self.searches += 1
        if self.count() == 0:
            self.misses += 1
            return []
        res = self._collection.query(
            query_texts=[query],
            n_results=min(k, self.count()),
            where={"kind": {"$in": _SEARCHABLE_KINDS}},
        )
        rows: list[dict[str, Any]] = []
        for text, meta, dist in zip(
            res["documents"][0], res["metadatas"][0], res["distances"][0]
        ):
            if dist > max_distance:
                continue
            rows.append(self._row(text, meta or {}, dist))
        if rows:
            self.hits += 1
        else:
            self.misses += 1
        return rows

    def get_part(self, part_number: str) -> dict[str, Any] | None:
        """Exact lookup of a part record by PS number — the one query that should
        never be left to fuzzy semantic ranking."""
        part_number = (part_number or "").strip().upper()
        if not part_number:
            return None
        try:
            res = self._collection.get(ids=[f"part:{part_number}"])
        except Exception:
            logger.exception("KB get_part failed for %s (non-fatal)", part_number)
            return None
        docs = res.get("documents") or []
        if not docs:
            return None
        meta = (res.get("metadatas") or [{}])[0] or {}
        # distance 0.0 — it's an exact id match.
        return self._row(docs[0], meta, 0.0)

    def get_part_by_oem(self, oem: str) -> dict[str, Any] | None:
        """Exact lookup of a part record by its OEM/manufacturer number — the
        alias resolver that lets a customer find a part by the number stamped on
        the old part rather than the PS number."""
        oem = (oem or "").strip().upper()
        if not oem:
            return None
        try:
            res = self._collection.get(where={"oem_part_number": oem})
        except Exception:
            logger.exception("KB get_part_by_oem failed for %s (non-fatal)", oem)
            return None
        docs = res.get("documents") or []
        if not docs:
            return None
        meta = (res.get("metadatas") or [{}])[0] or {}
        # distance 0.0 — exact alias match, treated like an id lookup.
        return self._row(docs[0], meta, 0.0)

    def _row(self, text: str, meta: dict[str, Any], dist: float) -> dict[str, Any]:
        """Build a result row, attaching an explicit freshness signal so the model
        doesn't have to derive staleness from created_at itself."""
        age_days = _age_days(meta.get("created_at", ""))
        return {
            "text": text,
            "metadata": meta,
            "distance": round(dist, 4),
            "age_days": age_days,
            "stale": age_days is None or age_days >= KB_STALE_AFTER_DAYS,
        }

    def count(self) -> int:
        return self._collection.count()

    def stats(self) -> dict[str, Any]:
        """Cache-effectiveness snapshot for /health."""
        hit_rate = round(self.hits / self.searches, 3) if self.searches else 0.0
        return {
            "kb_documents": self.count(),
            "searches": self.searches,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": hit_rate,
            "ingests": self.ingests,
        }

    # ----------------------------------------------------------------- ingest

    def add_part(self, card: dict[str, Any]) -> None:
        """Upsert a structured part record (from a show_part_card call)."""
        part_number = (card.get("part_number") or "").upper()
        if not part_number:
            return
        pieces = [f"{card.get('name', 'Part')} — PartSelect number {part_number}."]
        if card.get("brand"):
            pieces.append(f"Brand: {card['brand']}.")
        if card.get("oem_part_number"):
            pieces.append(f"OEM/manufacturer part number: {card['oem_part_number']}.")
        if card.get("replaces"):
            pieces.append(f"Replaces manufacturer number(s): {card['replaces']}.")
        if card.get("appliance_type"):
            pieces.append(f"Appliance: {card['appliance_type']}.")
        if card.get("price"):
            pieces.append(f"Price: {card['price']}.")
        if card.get("availability"):
            pieces.append(f"Availability: {card['availability']}.")
        if card.get("rating") is not None:
            reviews = (
                f" from {card['review_count']} reviews"
                if card.get("review_count") is not None
                else ""
            )
            pieces.append(f"Rated {card['rating']}/5{reviews}.")
        if card.get("image_url"):
            pieces.append(f"Image: {card['image_url']}")
        if card.get("install_difficulty"):
            pieces.append(f"Installation difficulty: {card['install_difficulty']}.")
        if card.get("install_time"):
            pieces.append(f"Estimated install time: {card['install_time']}.")
        if card.get("install_video_url"):
            pieces.append(f"Install video: {card['install_video_url']}")
        if card.get("fits_model"):
            pieces.append(f"Sold for model {card['fits_model']}.")
        if card.get("partselect_url"):
            pieces.append(f"Part page: {card['partselect_url']}")
        metadata: dict[str, Any] = {
            "kind": "part",
            "part_number": part_number,
            "url": card.get("partselect_url", ""),
            "created_at": _now(),
        }
        # Index the OEM/manufacturer number so the part is retrievable by EITHER
        # identifier — customers usually have the number stamped on the old part,
        # not the PS number. Only set when present (Chroma can't filter on it
        # otherwise, and a "" would falsely match empty lookups).
        oem = (card.get("oem_part_number") or "").upper()
        if oem:
            metadata["oem_part_number"] = oem
        self._upsert(
            doc_id=f"part:{part_number}",
            text=" ".join(pieces),
            metadata=metadata,
        )

    def add_answer(self, user_query: str, answer: str, source_urls: list[str]) -> None:
        """Store a grounded answer (only called for turns that used web_search)."""
        answer = answer.strip()
        if len(answer) < _MIN_ANSWER_CHARS:
            return
        text = f"Q: {user_query.strip()}\nA: {answer}"
        self._upsert(
            doc_id=f"answer:{_sha(text)}",
            text=text,
            metadata={
                "kind": "answer",
                "user_query": user_query.strip()[:300],
                "source_urls": ", ".join(dict.fromkeys(source_urls))[:1500],
                "created_at": _now(),
            },
        )

    def add_search_results(self, results: list[tuple[str, str]]) -> None:
        """Store lightweight (url, title) docs from web_search results."""
        for url, title in results:
            if not url or not title:
                continue
            self._upsert(
                doc_id=f"result:{_sha(url)}",
                text=title,
                metadata={"kind": "search_result", "url": url, "created_at": _now()},
            )

    def _upsert(self, doc_id: str, text: str, metadata: dict[str, Any]) -> None:
        try:
            with self._lock:
                self._collection.upsert(
                    ids=[doc_id], documents=[text], metadatas=[metadata]
                )
            self.ingests += 1
        except Exception:
            logger.exception("KB upsert failed for %s (non-fatal)", doc_id)

    # ------------------------------------------------------------- maintenance

    def prune(self, max_age_days: int = KB_TTL_DAYS) -> int:
        """Delete entries older than max_age_days so the store stays bounded.
        Called once on startup. Returns the number of docs removed."""
        try:
            res = self._collection.get(include=["metadatas"])
        except Exception:
            logger.exception("KB prune scan failed (non-fatal)")
            return 0
        ids = res.get("ids") or []
        metas = res.get("metadatas") or []
        stale_ids = [
            doc_id
            for doc_id, meta in zip(ids, metas)
            if (_age_days((meta or {}).get("created_at", "")) or 10**9) > max_age_days
        ]
        if not stale_ids:
            return 0
        try:
            with self._lock:
                self._collection.delete(ids=stale_ids)
        except Exception:
            logger.exception("KB prune delete failed (non-fatal)")
            return 0
        return len(stale_ids)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _age_days(created_at: str) -> int | None:
    """Whole days between a stored YYYY-MM-DD created_at and today (UTC).
    Returns None if the date is missing or unparseable."""
    if not created_at:
        return None
    try:
        created = datetime.strptime(created_at, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return max(0, (datetime.now(timezone.utc) - created).days)
