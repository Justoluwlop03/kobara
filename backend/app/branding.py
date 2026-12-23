"""Logo storage and colour checks for Staff → Website."""

import secrets
from pathlib import Path

from sqlalchemy.orm import Session

from app.ai.documents import BACKEND_DIR
from app.config import get_settings
from app.models import AppSetting

MAX_LOGO_BYTES = 1024 * 1024
LOGO_FILE_KEY = "logo_file"

# Checked against the file's first bytes, never its name or the browser's claim.
# SVG is not accepted: it can carry scripts.
_TYPES = {
    "png": ("image/png", lambda b: b.startswith(b"\x89PNG\r\n\x1a\n")),
    "jpg": ("image/jpeg", lambda b: b.startswith(b"\xff\xd8\xff")),
    "webp": ("image/webp", lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP"),
}


class BrandingError(Exception):
    pass


def _dir() -> Path:
    base = Path(get_settings().upload_dir)
    if not base.is_absolute():
        base = BACKEND_DIR / base
    d = base / "branding"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _set(db: Session, key: str, value: str) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


def current_logo(db: Session) -> tuple[Path, str] | None:
    row = db.get(AppSetting, LOGO_FILE_KEY)
    if not row or not row.value:
        return None
    ext = row.value.rsplit(".", 1)[-1]
    if ext not in _TYPES:
        return None
    path = _dir() / Path(row.value).name
    return (path, _TYPES[ext][0]) if path.exists() else None


def save_logo(db: Session, data: bytes) -> str:
    if len(data) > MAX_LOGO_BYTES:
        raise BrandingError("The logo must be smaller than 1 MB.")
    ext = next((e for e, (_, check) in _TYPES.items() if check(data)), None)
    if ext is None:
        raise BrandingError("Upload the logo as a PNG, JPG or WebP image.")
    remove_logo(db)
    name = f"logo-{secrets.token_hex(8)}.{ext}"
    (_dir() / name).write_bytes(data)
    _set(db, LOGO_FILE_KEY, name)
    url = f"/api/public/logo?v={name[5:13]}"  # new URL on every upload, so browsers fetch the new image
    _set(db, "logo_url", url)
    return url


def remove_logo(db: Session) -> None:
    row = db.get(AppSetting, LOGO_FILE_KEY)
    if row and row.value:
        (_dir() / Path(row.value).name).unlink(missing_ok=True)
        row.value = ""
    _set(db, "logo_url", "")


# ---- Colours --------------------------------------------------------------------------


def _luminance(hex_color: str) -> float:
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast_with_white(hex_color: str) -> float:
    """WCAG contrast ratio of white text on this colour (1 to 21)."""
    return round(1.05 / (_luminance(hex_color) + 0.05), 2)


MIN_CONTRAST = 3.0  # white button text must stay readable on the brand colours
