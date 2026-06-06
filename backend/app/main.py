"""FastAPI entrypoint for the PartSelect chat agent."""
import logging

import anthropic
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .agent.loop import stream_chat
from .config import CHROMA_DIR, CORS_ORIGINS
from .rag.knowledge_base import KnowledgeBase

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="PartSelect Chat Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

client = anthropic.Anthropic()
kb = KnowledgeBase(CHROMA_DIR)


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "kb_documents": kb.count()}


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
