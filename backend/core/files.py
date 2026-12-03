"""Upload checks for document files. Only types on the allowlist are accepted, and the bytes must match
the extension (a renamed .exe is not a .png). Nothing uploaded is ever served as HTML or script."""

import hashlib
import re
import unicodedata
import uuid
from pathlib import Path

IMAGE, PDF, TEXT, CSV = "image", "pdf", "text", "csv"

# extension: (kind, content type served back)
IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}
TEXT_EXTENSIONS = {
    ".txt", ".log", ".md", ".json", ".ini", ".cfg", ".toml", ".yaml", ".yml",
    ".c", ".h", ".cpp", ".hpp", ".cc", ".py", ".cmake", ".puml",
}
ALLOWED = {
    **{ext: (IMAGE, ct) for ext, ct in IMAGE_TYPES.items()},
    ".pdf": (PDF, "application/pdf"),
    ".csv": (CSV, "text/csv; charset=utf-8"),
    # Text is always sent back as text/plain, so a .json or .py file can never run in the browser.
    **{ext: (TEXT, "text/plain; charset=utf-8") for ext in TEXT_EXTENSIONS},
}
# Files with no extension that are still plain text (build files in firmware repos).
TEXT_NAMES = {"cmakelists.txt", "readme", "makefile", "license"}

SIGNATURES = {
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".gif": [b"GIF87a", b"GIF89a"],
    ".pdf": [b"%PDF-"],
}

NAME_MAX = 120


class UploadError(ValueError):
    pass


def allowed_list():
    return sorted(ALLOWED)


def kind_for(name):
    """(kind, content type) for an allowed file name, or None."""
    ext = Path(name).suffix.lower()
    if ext in ALLOWED:
        return ALLOWED[ext]
    if not ext and name.lower() in TEXT_NAMES:
        return TEXT, "text/plain; charset=utf-8"
    return None


def clean_name(raw):
    """A display name safe to show and to put in a Content-Disposition header. Never used as a path."""
    name = Path(str(raw).replace("\\", "/")).name
    name = unicodedata.normalize("NFC", name)
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")  # drop control characters
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        raise UploadError("The file needs a name.")
    if len(name) > NAME_MAX:
        stem, ext = Path(name).stem, Path(name).suffix
        name = stem[: NAME_MAX - len(ext)] + ext
    return name


def unique_name(name, taken):
    """`name`, or `name (2)`, `name (3)` ... so two uploads never overwrite each other."""
    if name.lower() not in taken:
        return name
    stem, ext = Path(name).stem, Path(name).suffix
    n = 2
    while f"{stem} ({n}){ext}".lower() in taken:
        n += 1
    return f"{stem} ({n}){ext}"


def check_upload(upload, max_bytes):
    """Validate an uploaded file. Returns (clean name, kind, content type, sha256). Raises UploadError."""
    name = clean_name(upload.name)
    found = kind_for(name)
    if found is None:
        kind = Path(name).suffix or "Files without an extension"
        raise UploadError(f"{kind} not allowed. Allowed: images, PDF, CSV and text/code files.")
    if upload.size == 0:
        raise UploadError("The file is empty.")
    if upload.size > max_bytes:
        raise UploadError(f"Files must be {max_bytes // (1024 * 1024)} MB or smaller.")

    kind, content_type = found
    upload.seek(0)
    head = upload.read(16)
    ext = Path(name).suffix.lower()
    if ext in SIGNATURES and not any(head.startswith(sig) for sig in SIGNATURES[ext]):
        raise UploadError(f"The file's contents don't match its {ext} extension.")
    if ext == ".webp" and not (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
        raise UploadError("The file's contents don't match its .webp extension.")

    digest = hashlib.sha256()
    text_bytes = bytearray() if kind in (TEXT, CSV) else None
    upload.seek(0)
    for chunk in upload.chunks():
        digest.update(chunk)
        if text_bytes is not None:
            text_bytes.extend(chunk)
    if text_bytes is not None:
        if b"\x00" in text_bytes:
            raise UploadError("Text files can't contain binary data.")
        try:
            bytes(text_bytes).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UploadError("Text files must be UTF-8.") from exc
    upload.seek(0)
    return name, kind, content_type, digest.hexdigest()


def storage_name(instance, filename):
    """Stored under a random name; the user's file name is display-only and never touches the disk path."""
    return f"attachments/{uuid.uuid4().hex}{Path(filename).suffix.lower()[:10]}"
