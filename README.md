# PartSelect Chat Agent — Instalily AI Case Study

A chat agent for the PartSelect e-commerce site, scoped to **refrigerator and dishwasher
parts**: part lookup, model compatibility, installation guidance, troubleshooting, and
order support.

## Architecture

```
React (frontend/, port 3000)
  └─ POST /api/chat — SSE stream → FastAPI (backend/, port 8000)
        └─ Agent loop · Claude claude-opus-4-8 · adaptive thinking · streaming
              ├─ search_knowledge_base (RAG: ChromaDB vector store, local embeddings)
              │                 → checked FIRST; holds real data from previous searches
              ├─ web_search   (Anthropic server-side tool, locked to partselect.com)
              │                 → live fallback for anything the KB doesn't cover
              ├─ show_part_card (UI tool — the model emits structured product cards)
              ├─ add_to_cart   (UI tool/stub — fills the cart panel; seam for a real
              │                 cart/checkout API)
              └─ check_order_status (stub — seam for a real order-management API)
        After each grounded turn: answers + part records + result links are embedded
        and upserted into the KB (post-stream, never blocks the user).
```

**Why live search instead of a scraper or seeded dataset:** partselect.com is behind
Akamai bot protection (direct requests return 403), but every part page, model page,
and repair guide is indexed by search engines. Locking Anthropic's server-side
`web_search` tool to `partselect.com` gives the agent real, current data for **any**
part number, model, or symptom the user types — with zero scraping infrastructure.

**Self-building RAG (no seeded data):** the ChromaDB knowledge base starts empty and
accumulates only real PartSelect data the agent itself verified via live search.
Repeat queries answer from retrieval — measured ~3× faster (≈11s vs ≈30s) and cheaper
(no search billing) — while novel queries transparently fall through to live search
and are ingested for next time. Embeddings are local (all-MiniLM-L6-v2 ONNX), so no
extra API key is needed; the store persists in `backend/data/chroma/`.

**Scope enforcement:** the system prompt restricts the agent to refrigerator/dishwasher
parts and instructs a one-sentence deflection for everything else; the search domain
lock means even off-script tool use can only surface PartSelect content.

## Project structure

```
backend/
  app/
    main.py              # FastAPI entrypoint (/health, /api/chat SSE)
    config.py            # env-driven settings
    agent/               # agentic loop, system prompt, tool definitions
    rag/                 # ChromaDB knowledge base (self-building)
  requirements.txt
  .env.example
frontend/
  src/
    api/api.js           # SSE client for /api/chat
    components/          # ChatWindow, ProductCard, SuggestedPrompts, TypingIndicator
  public/
  package.json
```

`backend/data/chroma/` (the vector store) is generated on first run and gitignored.

## Run

Backend:
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add ANTHROPIC_API_KEY
uvicorn app.main:app --reload --port 8000
```

Frontend:
```bash
cd frontend
npm install
npm start             # http://localhost:3000
```

Smoke test (backend only):
```bash
curl localhost:8000/health
curl -N localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"How can I install part number PS11752778?"}]}'
```

## Try it

- "How can I install part number PS11752778?"
- "Is part PS11752778 compatible with my WDT780SAEM1 model?"
- "The ice maker on my Whirlpool fridge is not working. How can I fix it?"
- Any other real part/model: "Tell me about PS11756692", "What pump fits a KitchenAid KDTE104ESS2?"
- Transactions: "Add PS11752778 to my cart" → cart panel in the header fills up
- Out of scope: "How do I fix my washing machine?" → polite deflection

## Extensibility

- **New tools** (cart, returns, inventory): add a definition + dispatch branch in
  `backend/app/agent/tools.py` — the loop and frontend need no changes.
- **More appliance categories**: widen the scope rules in `system_prompt.py`.
- **Official catalog API / DB**: slots in as another tool beside `web_search`.
- **Real order system**: replace the body of `_check_order_status()`.
- **Real cart/checkout**: replace the body of `_add_to_cart()` — the chat-side cart
  panel and `cart_update` event already model the UX.
- **UI events**: the SSE protocol (`text_delta`, `tool_status`, `product_cards`,
  `cart_update`) is extensible — new structured event types (e.g. order cards,
  diagrams) follow the same pattern as product cards.
