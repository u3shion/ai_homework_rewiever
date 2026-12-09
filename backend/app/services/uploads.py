import asyncio
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.core.config import settings
from app.core.exceptions import DomainValidationError


@dataclass(frozen=True, slots=True)
class PreparedUpload:
    original_filename: str
    safe_filename: str
    content_type: str
    size_bytes: int
    checksum_sha256: str


async def prepare_upload(
    file: BinaryIO,
    *,
    original_filename: str,
    content_type: str,
    allowed_content_types: list[str] | None = None,
) -> PreparedUpload:
    clean_name = Path(original_filename).name.strip()
    if not clean_name:
        raise DomainValidationError("The uploaded file must have a filename")
    normalized_content_type = content_type.lower().split(";", maxsplit=1)[0].strip()
    allowed = allowed_content_types or settings.allowed_upload_content_types
    if not any(
        normalized_content_type == rule
        or (rule.endswith("/") and normalized_content_type.startswith(rule))
        for rule in allowed
    ):
        raise DomainValidationError("This file type is not allowed")
    size_bytes, checksum_sha256 = await asyncio.to_thread(
        _inspect_file,
        file,
        settings.max_upload_size_bytes,
    )
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", clean_name).strip("._")
    return PreparedUpload(
        original_filename=clean_name[:255],
        safe_filename=(safe_name[:120] or "file"),
        content_type=normalized_content_type,
        size_bytes=size_bytes,
        checksum_sha256=checksum_sha256,
    )


def _inspect_file(file: BinaryIO, max_size: int) -> tuple[int, str]:
    file.seek(0)
    digest = hashlib.sha256()
    size = 0
    while chunk := file.read(1024 * 1024):
        size += len(chunk)
        if size > max_size:
            raise DomainValidationError("The uploaded file is too large")
        digest.update(chunk)
    file.seek(0)
    if size == 0:
        raise DomainValidationError("The uploaded file is empty")
    return size, digest.hexdigest()
