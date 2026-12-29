from threading import Lock
from uuid import UUID

import pymupdf
from fastapi import HTTPException, UploadFile

from ..config import settings

# PyMuPDF requires serialized access in this single-process worker.
pdf_lock = Lock()


def location(workspace: UUID, document: UUID):
    return settings.storage_dir / str(workspace) / f"{document}.pdf"


def validate(upload: UploadFile) -> bytes:
    if upload.content_type != "application/pdf" or not (
        upload.filename or ""
    ).lower().endswith(".pdf"):
        raise HTTPException(415, "Select a PDF file.")
    limit = settings.max_pdf_mb * 1024**2
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "PDF exceeds the upload limit.")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(422, "Invalid PDF header.")
    with pdf_lock:
        try:
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                if not pdf.is_pdf or pdf.needs_pass or not 1 <= len(pdf) <= 300:
                    raise HTTPException(422, "Use an unlocked PDF with 1–300 pages.")
        except (pymupdf.FileDataError, RuntimeError, ValueError):
            raise HTTPException(422, "Cannot read this PDF.") from None
    return data


def store(workspace: UUID, document: UUID, data: bytes):
    path = location(workspace, document)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("xb") as output:
        output.write(data)
