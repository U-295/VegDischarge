"""Optional LLM layer (Groq). Every caller has a deterministic fallback, so the system runs without a key."""
from .client import chat_json, status

__all__ = ["chat_json", "status"]
