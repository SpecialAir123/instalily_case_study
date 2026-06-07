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
from datetime import datetime, timezone
from typing import Any

import chromadb

logger = logging.getLogger(__name__)

_MIN_ANSWER_CHARS = 200


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:32]


class KnowledgeBase:
    def __init__(self, persist_dir: str):
        self._client = chromadb.PersistentClient(path=persist_dir)
        self._collection = self._client.get_or_create_collection(
            name="partselect_knowledge",
            metadata={"hnsw:space": "cosine"},
        )
        # Warm up the embedding model (first call downloads ~80MB ONNX weights)
        # so the first user turn isn't slowed by it.
        try:
            self.search("warmup", k=1)
        except Exception:
            logger.exception("KB warmup failed (non-fatal)")

    # ------------------------------------------------------------------ query

    def search(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        if self.count() == 0:
            return []
        res = self._collection.query(query_texts=[query], n_results=min(k, self.count()))
        rows: list[dict[str, Any]] = []
        for text, meta, dist in zip(
            res["documents"][0], res["metadatas"][0], res["distances"][0]
        ):
            rows.append({"text": text, "metadata": meta or {}, "distance": round(dist, 4)})
        return rows

    def count(self) -> int:
        return self._collection.count()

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
        self._upsert(
            doc_id=f"part:{part_number}",
            text=" ".join(pieces),
            metadata={
                "kind": "part",
                "part_number": part_number,
                "url": card.get("partselect_url", ""),
                "created_at": _now(),
            },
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
            self._collection.upsert(ids=[doc_id], documents=[text], metadatas=[metadata])
        except Exception:
            logger.exception("KB upsert failed for %s (non-fatal)", doc_id)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")
