"""File ingestion helpers (kept free of Streamlit so they can be unit-tested)."""
from __future__ import annotations

import io
import json
from typing import Any

from pypdf import PdfReader


def read_uploaded_text(filename: str, data: bytes) -> str:
    """Return plain text from an uploaded .txt or .pdf file."""
    if filename.lower().endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    return data.decode("utf-8", errors="replace")


def parse_certificate_json(data: bytes) -> tuple[dict[str, Any] | None, str | None]:
    """Parse an uploaded certificate. Returns (record, None) or (None, error_message)."""
    try:
        obj = json.loads(data.decode("utf-8"))
    except UnicodeDecodeError:
        return None, "File is not UTF-8 text."
    except json.JSONDecodeError as exc:
        return None, f"Not valid JSON (line {exc.lineno}, column {exc.colno})."
    if not isinstance(obj, dict):
        return None, "Expected a JSON object, such as an AeroAudit sealed certificate."
    return obj, None
