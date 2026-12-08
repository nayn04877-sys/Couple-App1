from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
}
ALLOWED_RECEIPT_TYPES = ALLOWED_IMAGE_TYPES | {"application/pdf": ".pdf"}
CHUNK = 64 * 1024


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).name)
    return cleaned[:120] or "file"


def save_upload(upload: UploadFile, *, subdir: str, allowed: dict[str, str]) -> Tuple[str, int, str]:
    settings = get_settings()
    mime = (upload.content_type or "").lower().split(";")[0].strip()
    if mime not in allowed:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported content type: {mime or 'unknown'}",
        )
    directory = settings.upload_path / subdir
    directory.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{allowed[mime]}"
    destination = directory / stored_name
    size = 0
    limit = settings.max_upload_mb * 1024 * 1024
    try:
        with destination.open("wb") as out:
            while chunk := upload.file.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds {settings.max_upload_mb} MB limit",
                    )
                out.write(chunk)
    except HTTPException:
        destination.unlink(missing_ok=True)
        raise
    if size == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty upload")
    if not _valid_signature(destination, mime):
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="File content does not match its content type")
    return f"{subdir}/{stored_name}", size, mime


def _valid_signature(path: Path, mime: str) -> bool:
    header = path.open("rb").read(32)
    if mime == "image/jpeg":
        return header.startswith(b"\xff\xd8\xff")
    if mime == "image/png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if mime == "image/webp":
        return header.startswith(b"RIFF") and header[8:12] == b"WEBP"
    if mime == "image/heic":
        return b"ftyp" in header[:16]
    if mime == "application/pdf":
        return header.startswith(b"%PDF")
    return False


def resolve_path(relative: str) -> Path:
    settings = get_settings()
    root = settings.upload_path.resolve()
    target = (root / relative).resolve()
    if not str(target).startswith(str(root)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path")
    return target
