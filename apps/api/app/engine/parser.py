from __future__ import annotations

import io
from pypdf import PdfReader


def extract_text_from_pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    pages: list[str] = []
    for page in reader.pages:
        extracted = page.extract_text() or ""
        if extracted.strip():
            pages.append(extracted.strip())
    return "\n\n".join(pages).strip()


def extract_text_from_upload(filename: str, content_type: str | None, data: bytes) -> str:
    lower_name = (filename or "").lower()
    is_pdf = lower_name.endswith(".pdf") or (content_type == "application/pdf") or data[:4] == b"%PDF"

    if is_pdf:
        text = extract_text_from_pdf(data)
        if not text:
            raise ValueError("PDF contains no extractable text layer (scanned image PDF without OCR).")
        return text

    try:
        decoded = data.decode("utf-8")
    except UnicodeDecodeError:
        decoded = data.decode("latin-1", errors="replace")

    cleaned = decoded.strip()
    if len(cleaned) < 20:
        raise ValueError("Uploaded resume text is too short (minimum 20 characters).")
    return cleaned
