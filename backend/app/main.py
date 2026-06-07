"""FastAPI entrypoint for the PartSelect chat agent."""
import logging

import anthropic
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .agent.loop import stream_chat
from .config import ANTHROPIC_API_KEY, CHROMA_DIR, CORS_ORIGINS
from .rag.knowledge_base import KnowledgeBase

logging.basicConfig(level=logging.INFO)

# Fail fast with a clear message rather than erroring on the first chat request.
if not ANTHROPIC_API_KEY:
    raise RuntimeError(
        "ANTHROPIC_API_KEY is not set — copy backend/.env.example to backend/.env "
        "and add your key."
    )

app = FastAPI(title="PartSelect Chat Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

client = anthropic.Anthropic()
kb = KnowledgeBase(CHROMA_DIR)

# Drop entries past their TTL on startup so the store stays bounded without a cron.
_pruned = kb.prune()
if _pruned:
    logging.getLogger(__name__).info("KB pruned %d stale documents on startup", _pruned)


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", **kb.stats()}


@app.post("/api/chat")
def chat(request: ChatRequest) -> StreamingResponse:
    messages = [{"role": m.role, "content": m.content} for m in request.messages]
    return StreamingResponse(
        stream_chat(client, messages, kb=kb),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
