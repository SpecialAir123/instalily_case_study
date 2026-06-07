"""Manual agentic loop streaming SSE events to the frontend.

SSE event types emitted:
- text_delta     {"text": str}            assistant tokens as they stream
- tool_status    {"text": str}            "Searching partselect.com…" etc.
- product_cards  {"cards": [...]}         structured parts for the UI to render
- cart_update    {"item": {...}}          a part added to the cart panel
- ping           {}                       keepalive between tool round-trips
- error          {"message": str}
- done           {}
"""
import json
import logging
import re
from collections.abc import Generator
from typing import Any

import anthropic

from ..config import MAX_LOOP_ITERATIONS, MAX_TOKENS, MODEL
from .system_prompt import SYSTEM_PROMPT
from .tools import TOOL_STATUS_LABELS, TOOLS, dispatch, extract_cards_from_urls

logger = logging.getLogger(__name__)

SYSTEM = [
    {
        "type": "text",
        "text": SYSTEM_PROMPT,
        "cache_control": {"type": "ephemeral"},
    }
]


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _collect_search_results(content: list[Any]) -> list[tuple[str, str]]:
    """Pull (url, title) pairs out of web_search_tool_result blocks."""
    pairs: list[tuple[str, str]] = []
    for block in content:
        if getattr(block, "type", None) != "web_search_tool_result":
            continue
        results = getattr(block, "content", None)
        if not isinstance(results, list):
            continue
        for item in results:
            url = getattr(item, "url", None)
            if url:
                pairs.append((url, getattr(item, "title", "") or ""))
    return pairs


def _last_user_text(messages: list[dict[str, Any]]) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user" and isinstance(msg.get("content"), str):
            return msg["content"]
    return ""


def _status_entity(user_query: str) -> str:
    """Pull a PS number or model number out of the user's question so the
    streamed status line can name what is being searched."""
    m = re.search(r"\bPS\d{5,}\b", user_query, re.IGNORECASE)
    if m:
        return m.group(0).upper()
    # Model numbers: uppercase alphanumeric tokens that contain a digit, e.g. WDT780SAEM1.
    m = re.search(r"\b(?=[A-Z0-9-]*\d)[A-Z][A-Z0-9-]{5,}\b", user_query)
    if m:
        return m.group(0)
    return ""


def stream_chat(
    client: anthropic.Anthropic,
    messages: list[dict[str, Any]],
    kb: Any = None,
) -> Generator[str, None, None]:
    """Run the agent loop for one user turn, yielding SSE frames."""
    user_query = _last_user_text(messages)
    status_entity = _status_entity(user_query)
    search_results: list[tuple[str, str]] = []
    shown_cards: list[dict[str, Any]] = []
    answer_text_parts: list[str] = []
    cards_shown = False

    # A text block that starts after earlier answer text (either side of a tool
    # call) should begin a new paragraph, not butt up against the previous
    # sentence ("…to your cart.Done!").
    needs_separator = False

    try:
        for _ in range(MAX_LOOP_ITERATIONS):
            # Keepalive so proxies/clients don't kill the stream during the
            # silent gaps between tool round-trips.
            yield _sse("ping", {})
            with client.messages.stream(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                thinking={"type": "adaptive"},
                system=SYSTEM,
                tools=TOOLS,
                messages=messages,
            ) as stream:
                for event in stream:
                    if event.type == "content_block_start":
                        block = event.content_block
                        if block.type == "text" and answer_text_parts:
                            needs_separator = True
                        elif block.type in ("server_tool_use", "tool_use"):
                            label = TOOL_STATUS_LABELS.get(block.name)
                            if status_entity and block.name == "web_search":
                                label = f"Searching PartSelect for {status_entity}…"
                            elif status_entity and block.name == "search_knowledge_base":
                                label = f"Checking knowledge base for {status_entity}…"
                            if label:
                                yield _sse("tool_status", {"text": label})
                    elif (
                        event.type == "content_block_delta"
                        and event.delta.type == "text_delta"
                    ):
                        if needs_separator:
                            needs_separator = False
                            answer_text_parts.append("\n\n")
                            yield _sse("text_delta", {"text": "\n\n"})
                        answer_text_parts.append(event.delta.text)
                        yield _sse("text_delta", {"text": event.delta.text})
                final = stream.get_final_message()

            yield _sse("ping", {})
            messages.append({"role": "assistant", "content": final.content})
            search_results.extend(_collect_search_results(final.content))

            if final.stop_reason == "pause_turn":
                # Server-side tool loop hit its iteration limit; re-send to resume.
                continue
            if final.stop_reason != "tool_use":
                break

            # Execute client-side tools and feed results back.
            tool_results: list[dict[str, Any]] = []
            for block in final.content:
                if block.type != "tool_use":
                    continue
                if block.name == "show_part_card":
                    cards = (block.input or {}).get("parts", [])
                    if cards:
                        cards_shown = True
                        shown_cards.extend(cards)
                        yield _sse("product_cards", {"cards": cards})
                result = dispatch(block.name, block.input or {}, kb=kb)
                if block.name == "add_to_cart" and result.get("added"):
                    yield _sse("cart_update", {"item": result["item"]})
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result),
                        "is_error": "error" in result,
                    }
                )
            messages.append({"role": "user", "content": tool_results})
        else:
            logger.warning("Agent loop hit MAX_LOOP_ITERATIONS")
            # Tell the user instead of cutting the answer off silently. Not
            # appended to answer_text_parts — it isn't grounded content and
            # must not be ingested into the KB.
            yield _sse(
                "text_delta",
                {
                    "text": (
                        "\n\n_I hit my research limit for this turn — ask me to "
                        "continue and I'll keep digging._"
                    )
                },
            )

        # Fallback: if the model cited part pages but never called show_part_card,
        # derive cards from the search-result URLs so the UI still gets structure.
        if not cards_shown and search_results:
            fallback = extract_cards_from_urls([u for u, _ in search_results])[:3]
            if fallback:
                shown_cards.extend(fallback)
                yield _sse("product_cards", {"cards": fallback})

    except anthropic.APIError as exc:
        logger.exception("Anthropic API error")
        yield _sse(
            "error",
            {"message": f"The assistant hit an API error ({exc.__class__.__name__}). Please try again."},
        )
    except Exception:
        logger.exception("Unexpected error in agent loop")
        yield _sse("error", {"message": "Something went wrong. Please try again."})

    yield _sse("done", {})

    # Ingest this turn's findings into the knowledge base AFTER the stream is done,
    # so embedding latency never delays the user. Only turns that actually searched
    # partselect.com are ingested (deflections / clarifying questions are not).
    if kb is not None and search_results:
        try:
            for card in shown_cards:
                kb.add_part(card)
            kb.add_answer(
                user_query,
                "".join(answer_text_parts),
                [url for url, _ in search_results],
            )
            kb.add_search_results(search_results)
            logger.info("KB ingested turn — %d documents total", kb.count())
        except Exception:
            logger.exception("KB ingestion failed (non-fatal)")
