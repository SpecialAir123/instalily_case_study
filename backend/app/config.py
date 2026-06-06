"""Application configuration, loaded once at import time."""
import os

from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
MODEL = os.environ.get("PARTSELECT_AGENT_MODEL", "claude-opus-4-8")
MAX_TOKENS = int(os.environ.get("PARTSELECT_AGENT_MAX_TOKENS", "4096"))

# Hard cap on agent-loop iterations (tool round-trips + pause_turn continuations).
MAX_LOOP_ITERATIONS = 8

# Persistent vector store for the self-building knowledge base (RAG layer).
CHROMA_DIR = os.environ.get(
    "PARTSELECT_CHROMA_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "chroma"),
)

CORS_ORIGINS = os.environ.get(
    "PARTSELECT_CORS_ORIGINS", "http://localhost:3000,http://localhost:3001"
).split(",")
