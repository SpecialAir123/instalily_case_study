"""Tool definitions and client-side dispatch.

Three tools:
- web_search (server-side, Anthropic-executed): the live data source. Restricted to
  partselect.com. PartSelect blocks direct scraping (Akamai), but its catalog, model
  pages, and repair guides are fully indexed by search engines, so search results carry
  real part names, brands, OEM numbers, prices, and model-compatibility hints.
- show_part_card (client-side UI tool): lets the model turn real search data into
  structured product cards rendered by the frontend.
- add_to_cart (client-side stub): adds a part to the cart shown in the chat UI; the
  integration point where a real cart/checkout API would plug in.
- check_order_status (client-side stub): order data has no public source; this is the
  integration point where a real order-management API would plug in.
"""
import re
from typing import Any

# ---------------------------------------------------------------------------
# Tool definitions sent to the API
# ---------------------------------------------------------------------------

SEARCH_KNOWLEDGE_BASE_TOOL = {
    "name": "search_knowledge_base",
    "description": (
        "Semantic search over the knowledge base of verified PartSelect data gathered "
        "from previous partselect.com searches (part records, grounded answers, part-page "
        "links). ALWAYS call this FIRST for any part, model, compatibility, installation, "
        "or repair question — it is instant and free. If it returns nothing relevant, "
        "fall back to web_search. Result metadata carries the source url/source_urls — "
        "cite those links in your answer — and a created_at date: re-verify price, "
        "stock, and compatibility claims with web_search when the entry isn't from today."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": (
                    "Natural-language search query, e.g. 'PS11752778 installation' or "
                    "'Whirlpool refrigerator ice maker not working'"
                ),
            }
        },
        "required": ["query"],
    },
}

# Note: the newer web_search_20260209 runs its "dynamic filtering" inside a server-side
# code-execution container, and when the model also calls a custom tool in the same turn
# the follow-up request demands a container id the response doesn't expose
# (container=None) — a 400. The 20250305 version searches identically without the
# code-execution wrapper, so the multi-turn tool loop works cleanly.
WEB_SEARCH_TOOL = {
    "type": "web_search_20250305",
    "name": "web_search",
    "allowed_domains": ["partselect.com"],
    "max_uses": 8,
}

SHOW_PART_CARD_TOOL = {
    "name": "show_part_card",
    "description": (
        "Display rich product card(s) in the chat UI for specific parts you have "
        "identified from partselect.com search results. ALWAYS call this when your "
        "answer recommends, describes, or confirms specific part(s). Pass every part "
        "relevant to the answer in one call. Use only real data taken from search "
        "results — leave optional fields out if unknown."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "parts": {
                "type": "array",
                "description": "The parts to display as cards.",
                "items": {
                    "type": "object",
                    "properties": {
                        "part_number": {
                            "type": "string",
                            "description": "PartSelect number, e.g. PS11752778",
                        },
                        "name": {
                            "type": "string",
                            "description": "Part name, e.g. Refrigerator Door Shelf Bin",
                        },
                        "brand": {
                            "type": "string",
                            "description": "Manufacturer brand, e.g. Whirlpool",
                        },
                        "appliance_type": {
                            "type": "string",
                            "enum": ["refrigerator", "dishwasher", "other"],
                        },
                        "oem_part_number": {
                            "type": "string",
                            "description": "Manufacturer/OEM part number, e.g. WPW10321304",
                        },
                        "replaces": {
                            "type": "string",
                            "description": (
                                "Older manufacturer number(s) this part supersedes, "
                                "if shown, e.g. W10321304"
                            ),
                        },
                        "price": {
                            "type": "string",
                            "description": "Price with currency symbol if known, e.g. $36.18",
                        },
                        "availability": {
                            "type": "string",
                            "description": (
                                "Stock status as shown by partselect.com, e.g. "
                                "In Stock / Special Order / No Longer Available"
                            ),
                        },
                        "rating": {
                            "type": "number",
                            "description": "Average customer rating out of 5, e.g. 4.7, if known",
                            "minimum": 0,
                            "maximum": 5,
                        },
                        "review_count": {
                            "type": "integer",
                            "description": "Number of customer reviews, if known",
                            "minimum": 0,
                        },
                        "image_url": {
                            "type": "string",
                            "description": (
                                "Full URL of the product image on partselect.com, if it "
                                "appears in search results"
                            ),
                        },
                        "partselect_url": {
                            "type": "string",
                            "description": "Full partselect.com URL of the part page",
                        },
                        "install_difficulty": {
                            "type": "string",
                            "description": "e.g. Really Easy / Easy / Moderate, if known",
                        },
                        "install_time": {
                            "type": "string",
                            "description": "Estimated install time if known, e.g. 15-30 mins",
                        },
                        "install_video_url": {
                            "type": "string",
                            "description": "URL of the install video on the part page, if known",
                        },
                    },
                    "required": ["part_number", "name"],
                },
            }
        },
        "required": ["parts"],
    },
}

CHECK_ORDER_STATUS_TOOL = {
    "name": "check_order_status",
    "description": (
        "Look up the status of a PartSelect order. Call this when the user asks about "
        "an order and has provided an order number. (Demo stub: returns simulated "
        "status — this is the seam where the real order-management API plugs in.)"
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "order_id": {
                "type": "string",
                "description": "The customer's PartSelect order number",
            }
        },
        "required": ["order_id"],
    },
}

ADD_TO_CART_TOOL = {
    "name": "add_to_cart",
    "description": (
        "Add a part to the customer's shopping cart. Call this when the user asks to "
        "buy, order, or add a specific part to their cart. Use only real part data "
        "taken from search results — confirm the exact part with the user first if "
        "there is any ambiguity. (Demo stub: the cart lives in the chat UI — this is "
        "the seam where the real cart/checkout API plugs in.)"
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "part_number": {
                "type": "string",
                "description": (
                    "PartSelect number (e.g. PS11752778) or the manufacturer/OEM "
                    "number (e.g. WPW10321304) — either is accepted and resolved to "
                    "the PartSelect part."
                ),
            },
            "name": {
                "type": "string",
                "description": "Part name, e.g. Refrigerator Door Shelf Bin",
            },
            "price": {
                "type": "string",
                "description": "Price with currency symbol if known, e.g. $36.18",
            },
            "quantity": {
                "type": "integer",
                "description": "How many to add (default 1)",
                "minimum": 1,
            },
            "partselect_url": {
                "type": "string",
                "description": "Full partselect.com URL of the part page",
            },
        },
        "required": ["part_number", "name"],
    },
}

TOOLS = [
    SEARCH_KNOWLEDGE_BASE_TOOL,
    WEB_SEARCH_TOOL,
    SHOW_PART_CARD_TOOL,
    ADD_TO_CART_TOOL,
    CHECK_ORDER_STATUS_TOOL,
]

# Friendly status lines streamed to the UI while a tool runs.
TOOL_STATUS_LABELS = {
    "search_knowledge_base": "Checking knowledge base…",
    "web_search": "Searching partselect.com…",
    "show_part_card": "Preparing product cards…",
    "add_to_cart": "Adding to cart…",
    "check_order_status": "Checking order status…",
}

# ---------------------------------------------------------------------------
# Client-side dispatch
# ---------------------------------------------------------------------------


def dispatch(name: str, tool_input: dict[str, Any], kb: Any = None) -> dict[str, Any]:
    """Execute a client-side tool and return a JSON-serializable result."""
    if name == "search_knowledge_base":
        return _search_knowledge_base(kb, tool_input.get("query", ""))
    if name == "show_part_card":
        parts = tool_input.get("parts", [])
        return {"displayed": True, "count": len(parts)}
    if name == "add_to_cart":
        return _add_to_cart(tool_input, kb=kb)
    if name == "check_order_status":
        return _check_order_status(tool_input.get("order_id", ""))
    return {"error": f"Unknown tool: {name}"}


def _add_to_cart(tool_input: dict[str, Any], kb: Any = None) -> dict[str, Any]:
    """Demo stub. A real implementation would call the cart/checkout API here."""
    part_number = str(tool_input.get("part_number", "")).strip().upper()
    if not re.fullmatch(r"PS\d+", part_number):
        # The customer may have given the manufacturer/OEM number instead of the
        # PS number — resolve it to the PartSelect part before giving up.
        resolved = kb.get_part_by_oem(part_number) if kb is not None else None
        if resolved:
            part_number = (resolved.get("metadata") or {}).get(
                "part_number", part_number
            )
        else:
            return {
                "error": (
                    "That doesn't look like a PartSelect (PS…) or manufacturer "
                    "part number I recognize. PS numbers look like PS11752778."
                )
            }
    item = {
        "part_number": part_number,
        "name": tool_input.get("name", ""),
        "price": tool_input.get("price"),
        "quantity": max(1, int(tool_input.get("quantity") or 1)),
        "partselect_url": tool_input.get("partselect_url"),
    }
    return {
        "added": True,
        "item": item,
        "note": "Simulated — integrate the real cart API here.",
    }


_PS_NUMBER_RE = re.compile(r"\bPS\d{5,}\b", re.IGNORECASE)

# Alphanumeric tokens that contain a digit — candidate OEM/manufacturer numbers
# (e.g. WPW10321304, W10321304, 2198202). We don't try to tell an OEM number apart
# from an appliance model number; we just look each up against the OEM alias index,
# and a model number simply returns nothing.
_OEM_CANDIDATE_RE = re.compile(r"\b(?=[A-Z0-9-]*\d)[A-Z0-9][A-Z0-9-]{4,}\b")


def _search_knowledge_base(kb: Any, query: str) -> dict[str, Any]:
    if kb is None or not query.strip():
        return {"results": [], "note": "Knowledge base unavailable — use web_search."}
    # Exact part-number lookups should never be left to fuzzy ranking: if the query
    # names a PS number, pull that record directly and lead with it.
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    m = _PS_NUMBER_RE.search(query)
    if m:
        exact = kb.get_part(m.group(0).upper())
        if exact:
            results.append(exact)
            seen.add(m.group(0).upper())
    # No PS number matched — the customer may have given the manufacturer/OEM
    # number instead. Resolve it through the OEM alias index and lead with it.
    if not results:
        for tok in _OEM_CANDIDATE_RE.findall(query.upper()):
            if tok in seen:
                continue
            hit = kb.get_part_by_oem(tok)
            if hit:
                results.append(hit)
                seen.add((hit.get("metadata") or {}).get("part_number", tok))
                break
    for row in kb.search(query, k=5):
        pn = (row.get("metadata") or {}).get("part_number", "")
        if pn and pn in seen:
            continue
        results.append(row)
    if not results:
        return {
            "results": [],
            "note": "Knowledge base has nothing relevant yet — use web_search.",
        }
    return {"results": results}


def _check_order_status(order_id: str) -> dict[str, Any]:
    """Demo stub. A real implementation would call the order-management system here."""
    order_id = order_id.strip()
    if not re.fullmatch(r"[A-Za-z0-9-]{5,20}", order_id):
        return {
            "error": (
                "That doesn't look like a valid PartSelect order number. "
                "Order numbers are 5-20 letters/digits."
            )
        }
    # Deterministic simulated status so demos are repeatable.
    statuses = ["Processing", "Shipped", "Out for delivery", "Delivered"]
    status = statuses[sum(ord(c) for c in order_id) % len(statuses)]
    result: dict[str, Any] = {
        "order_id": order_id,
        "status": status,
        "note": "Simulated response — integrate the real order API here.",
    }
    if status == "Shipped":
        result["carrier"] = "UPS"
        result["tracking_number"] = f"1Z999{abs(hash(order_id)) % 10**10:010d}"
    return result


# ---------------------------------------------------------------------------
# Fallback card extraction from web_search result URLs
# ---------------------------------------------------------------------------

# PartSelect part-page slugs look like:
#   https://www.partselect.com/PS11752778-Whirlpool-WPW10321304-Refrigerator-Door-Shelf-Bin.htm
_PART_URL_RE = re.compile(
    r"partselect\.com/(PS\d+)-([A-Za-z]+)-([A-Za-z0-9]+)-([A-Za-z0-9-]+)\.htm",
    re.IGNORECASE,
)

# A "?ModelNum=<model>" query param on a part-page URL means PartSelect served the
# part for that model — direct compatibility evidence worth keeping on the card.
_MODELNUM_RE = re.compile(r"[?&]ModelNum=([A-Za-z0-9-]+)", re.IGNORECASE)


def extract_cards_from_urls(urls: list[str]) -> list[dict[str, Any]]:
    """Parse part metadata out of partselect.com part-page URLs.

    Used as a fallback to surface cards when the model answers from search results
    without calling show_part_card.
    """
    cards: list[dict[str, Any]] = []
    seen: set[str] = set()
    for url in urls:
        m = _PART_URL_RE.search(url)
        if not m:
            continue
        part_number, brand, oem, slug = m.groups()
        if part_number.upper() in seen:
            continue
        seen.add(part_number.upper())
        name = slug.replace("-", " ")
        appliance = "other"
        lowered = name.lower()
        if "refrigerator" in lowered or "fridge" in lowered:
            appliance = "refrigerator"
        elif "dishwasher" in lowered:
            appliance = "dishwasher"
        card = {
            "part_number": part_number.upper(),
            "name": name,
            "brand": brand,
            "oem_part_number": oem,
            "appliance_type": appliance,
            "partselect_url": url.split("?")[0],
        }
        model_match = _MODELNUM_RE.search(url)
        if model_match:
            card["fits_model"] = model_match.group(1).upper()
        cards.append(card)
    return cards
