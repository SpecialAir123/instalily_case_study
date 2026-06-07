# PartSelect Chat Agent — Instalily AI Case Study

A chat agent for the PartSelect e-commerce site, scoped to **refrigerator and dishwasher
parts**: part lookup, model compatibility, installation guidance, troubleshooting, and
order support.

## Features

- **Streaming chat** — token-by-token SSE with live tool-status lines
  ("Searching PartSelect for PS11752778…"), Stop/Retry, and persisted history.
- **Rich product cards** — image, price, stock status, customer rating, install
  difficulty/time, and install-video link, all from live partselect.com data.
- **Agent-driven cart** — "add it to my cart" fills the header cart panel
  (demo stub; the seam for a real checkout API), with quick-action follow-up
  chips after every recommendation.
- **Self-building RAG** — answers repeat questions from a local vector store that
  accumulates only agent-verified data. Exact part-number lookups, a cosine-distance
  relevance cutoff, and per-result freshness flags keep retrieval precise; novel or
  stale queries fall through to live search.
- **Strict scope** — refrigerator/dishwasher only; everything else gets a
  one-sentence deflection, and the search tool is domain-locked to partselect.com.

## Architecture

One chat turn flows React → FastAPI SSE → an agent loop that consults the
**knowledge base first** and falls back to **live web search** only on a miss or
stale entry. After the stream finishes, the turn's verified data is folded back
into the store (never blocking the user).

```mermaid
flowchart TD
    U["User message"] --> API["FastAPI · POST /api/chat (SSE)<br/>backend/, port 8000"]
    API --> LOOP["Agent loop — Claude opus-4-8 · adaptive thinking"]

    LOOP --> KB["search_knowledge_base (always first)"]
    KB --> EXACT{"PS-number in query?"}
    EXACT -->|yes| GET["get_part() — exact id lookup"]
    EXACT -->|no| SEM["semantic search<br/>cosine ≤ KB_MAX_DISTANCE · kind ∈ {part, answer}"]
    GET --> ROWS["results + age_days / stale flag"]
    SEM --> ROWS
    ROWS --> CHK{"relevant & fresh?"}
    CHK -->|yes| ANS["Compose grounded answer"]
    CHK -->|miss / stale| WS["web_search<br/>server-side · locked to partselect.com"]
    WS --> ANS

    ANS --> CARDS["show_part_card → product cards"]
    ANS --> STREAM["stream tokens + tool_status → React UI (port 3000)"]
    STREAM --> DONE["done"]

    KB <-->|query| STORE[("ChromaDB store<br/>local ONNX embeddings")]
    DONE -.->|post-stream · lock-guarded upsert| STORE
    BOOT(["app startup"]) -.->|prune entries > KB_TTL_DAYS| STORE
```

Two more tools hang off the same loop as integration seams: **add_to_cart**
(fills the header cart panel — stub for a real cart/checkout API) and
**check_order_status** (stub for a real order-management API). When the model
answers from search results but skips `show_part_card`, a URL→card fallback parser
still surfaces structured cards.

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

Retrieval is tuned for accuracy over recall: a PS-number in the query triggers an
exact id lookup (never left to fuzzy ranking), semantic hits beyond `KB_MAX_DISTANCE`
are dropped so a near-miss routes to live search instead of returning junk, and bare
link docs are excluded from ranking so they don't dilute parts/answers. Every result
carries an `age_days`/`stale` flag (controlled by `KB_STALE_AFTER_DAYS`) so the model
re-verifies anything old, and entries past `KB_TTL_DAYS` are pruned on startup to keep
the store bounded. Concurrent post-stream ingests are serialized with a lock against
the shared store, and `/health` exposes cache hit-rate (`searches`/`hits`/`misses`)
so you can see how often the KB saves a live search.

**Scope enforcement:** the system prompt restricts the agent to refrigerator/dishwasher
parts and instructs a one-sentence deflection for everything else; the search domain
lock means even off-script tool use can only surface PartSelect content.

## Project structure

```
.
├── README.md
├── backend/                       # FastAPI service (Python 3.11+)
│   ├── app/
│   │   ├── main.py                #   entrypoint: CORS, request models, /health, /api/chat (SSE)
│   │   ├── config.py              #   env-driven settings: model, max tokens, CORS, Chroma dir,
│   │   │                          #   KB tunables (max distance, stale-after days, TTL)
│   │   ├── agent/
│   │   │   ├── loop.py            #   agentic loop: streams tokens, dispatches tools, emits
│   │   │   │                      #   SSE events, ingests results into the KB post-stream
│   │   │   ├── system_prompt.py   #   scope rules, retrieve-first data policy, compatibility
│   │   │   │                      #   procedure, card/cart instructions (byte-stable for caching)
│   │   │   └── tools.py           #   tool schemas (web_search, search_knowledge_base,
│   │   │                          #   show_part_card, add_to_cart, check_order_status)
│   │   │                          #   + client-side dispatch + URL→card fallback parser
│   │   └── rag/
│   │       └── knowledge_base.py  #   self-building ChromaDB store: part records, grounded
│   │                              #   answers, search-result links (local ONNX embeddings);
│   │                              #   exact-id lookup, distance cutoff, freshness flags,
│   │                              #   TTL prune, write lock, hit-rate counters
│   ├── data/chroma/               #   vector store — generated on first run, gitignored
│   ├── requirements.txt
│   └── .env.example               #   ANTHROPIC_API_KEY template → copy to .env
└── frontend/                      # React app (Create React App)
    ├── public/index.html
    ├── src/
    │   ├── index.js               #   React entry
    │   ├── App.js                 #   header + cart state (localStorage) + error boundary
    │   ├── api/api.js             #   SSE client: async generator over /api/chat frames
    │   └── components/
    │       ├── ChatWindow.js      #   messages, streaming, Stop/Retry, history sanitizer,
    │       │                      #   suggested + follow-up prompt chips
    │       ├── ProductCard.js     #   part card: image, price, stock, rating, install info
    │       ├── Cart.js            #   header cart button + dropdown panel + checkout link
    │       ├── SuggestedPrompts.js#   chip row (welcome prompts / quick actions)
    │       ├── TypingIndicator.js #   animated dots / tool-status line
    │       └── ErrorBoundary.js   #   render-error fallback with chat reset
    └── package.json
```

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
curl localhost:8000/health   # status + KB doc count and cache hit-rate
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
