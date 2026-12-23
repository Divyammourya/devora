"""Which browser origins may talk to the backend."""

UI_ORIGINS = (
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "tauri://localhost",
    "http://tauri.localhost",  # Tauri on Windows
)
_API_DOCS = ("http://localhost:8000", "http://127.0.0.1:8000")


def origin_allowed(origin: str | None) -> bool:
    """Non-browser clients send no Origin header and are allowed."""
    return origin is None or origin in UI_ORIGINS + _API_DOCS
