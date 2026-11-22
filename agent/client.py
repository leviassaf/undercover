"""A small client for the UnderCover backend."""

import httpx

BACKEND_URL = "http://localhost:8000"


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=10)


def call(method: str, path: str, body: dict | None = None) -> str:
    """Call the backend and return what it says, errors included."""
    with backend() as client:
        response = client.request(method, path, json=body)
    if response.is_error:
        return f"Error {response.status_code}: {response.text}"
    return response.text


def is_error(text: str) -> bool:
    """Say whether text came back from `call` as an error."""
    return text.startswith("Error ")
