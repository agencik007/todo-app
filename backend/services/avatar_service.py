"""
Avatar service - storing avatar files and importing a provider's avatar.

The upload route and the one-time import share the storage rules: the format is
decided by the file's own bytes and the stored name is random. The import
downloads a URL supplied by a third party, so it treats it as hostile.
"""

import logging
import os
import re
import secrets
import shutil
from pathlib import Path

import anyio
import httpx2
from sqlalchemy import update
from sqlalchemy.orm import Session

from models.user import User

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path("uploadedFiles")
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB

# The client's timeout applies to each read, so a server sending a byte at a
# time could keep a download open for ever without a limit on the whole of it.
DOWNLOAD_DEADLINE_SECONDS = 10.0

_GITHUB_AVATAR_HOST = "avatars.githubusercontent.com"
_GOOGLE_AVATAR_HOST = re.compile(r"lh[3-6]\.googleusercontent\.com")

# Magic-byte signatures for each allowed image format. The client-supplied
# Content-Type and filename are never trusted for the actual saved
# extension - only what the file's own bytes say it is.
_IMAGE_SIGNATURES: list[tuple[bytes, str]] = [
    (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"\xff\xd8\xff", ".jpg"),
    (b"GIF87a", ".gif"),
    (b"GIF89a", ".gif"),
]
MAX_SIGNATURE_BYTES = 12  # WEBP's signature spans the first 12 bytes


def sniff_image_extension(prefix: bytes) -> str | None:
    """
    Identify an image's real format from its leading bytes.

    Returns the matching file extension, or None if the prefix doesn't
    match any allowed image format.
    """
    for signature, extension in _IMAGE_SIGNATURES:
        if prefix.startswith(signature):
            return extension

    if len(prefix) >= 12 and prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP":
        return ".webp"

    return None


def store_avatar(user_id: int, temp_path: Path, extension: str) -> str:
    """
    Move a checked image into the user's upload directory.

    Args:
        user_id: Owner of the avatar.
        temp_path: The image, already inside the user's upload directory.
        extension: Extension returned by sniff_image_extension.

    Returns:
        str: URL under which the file is served.
    """
    # Random filename (not a fixed "avatar.ext") so URLs can't be reached
    # by guessing user IDs alone - the token is also required.
    filename = f"{secrets.token_urlsafe(16)}{extension}"
    os.replace(temp_path, UPLOAD_DIR / str(user_id) / filename)
    return f"/uploads/{user_id}/{filename}"


def remove_user_uploads(user_id: int) -> None:
    """Delete the user's upload directory, logging (not raising) on failure."""
    try:
        user_dir = UPLOAD_DIR / str(user_id)
        if user_dir.exists():
            shutil.rmtree(user_dir)
    except Exception:
        logger.exception("Error deleting user uploads")


def _http_client() -> httpx2.AsyncClient:
    """Client for avatar downloads; tests replace it."""
    return httpx2.AsyncClient(timeout=5.0, follow_redirects=False)


def _allowed_url(url: str) -> httpx2.URL | None:
    """
    Return the parsed URL if it points at a provider's avatar host, else None.

    The caller requests the returned object, so what was checked is what gets
    fetched.
    """
    parsed = httpx2.URL(url)
    if parsed.scheme != "https" or parsed.userinfo or parsed.port not in (None, 443):
        return None
    if parsed.host != _GITHUB_AVATAR_HOST and not _GOOGLE_AVATAR_HOST.fullmatch(
        parsed.host
    ):
        return None
    return parsed


async def download_avatar(url: str) -> bytes | None:
    """
    Download an avatar from a provider's avatar host.

    Args:
        url: Address reported by the provider.

    Returns:
        bytes | None: The body, or None if the address is not allowed, the
        answer is not a plain 200, it is too large or slow, or anything else
        goes wrong.
    """
    try:
        target = _allowed_url(url)
        if target is None:
            return None

        with anyio.fail_after(DOWNLOAD_DEADLINE_SECONDS):
            async with (
                _http_client() as client,
                # No compression: a small answer could expand far past the limit
                client.stream(
                    "GET", target, headers={"Accept-Encoding": "identity"}
                ) as response,
            ):
                encoding = response.headers.get("Content-Encoding", "identity")
                if response.status_code != 200 or encoding != "identity":
                    return None

                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_FILE_SIZE:
                        return None
                return bytes(body)
    except Exception:
        logger.warning("Avatar download failed", exc_info=True)
        return None


async def import_avatar(db: Session, user: User, url: str | None) -> None:
    """
    Give a user without an avatar the one their provider reports.

    A failure never blocks the sign-in or connection that asked for it: nothing
    is raised and no file is left behind.

    No transaction is open while the image downloads, so a slow provider does
    not keep a pooled database connection busy. Objects loaded in the session
    are expired by that.

    Args:
        db: Database session with no pending changes, which would be lost: its
            transaction is ended before the download. The new avatar is
            committed here.
        user: The account to update.
        url: Avatar address reported by the provider, if any.
    """
    temp_path: Path | None = None
    unrecorded_path: Path | None = None
    try:
        if not url:
            return
        user_id, has_avatar = user.id, bool(user.avatar_url)
        # Reading them began a transaction; the download can take seconds
        db.rollback()
        if has_avatar:
            return

        data = await download_avatar(url)
        if data is None:
            return
        extension = sniff_image_extension(data[:MAX_SIGNATURE_BYTES])
        if extension is None:
            return

        user_dir = UPLOAD_DIR / str(user_id)
        user_dir.mkdir(parents=True, exist_ok=True)
        temp_path = user_dir / f".avatar-import-{secrets.token_hex(8)}.tmp"
        await anyio.Path(temp_path).write_bytes(data)
        avatar_url = store_avatar(user_id, temp_path, extension)
        unrecorded_path = user_dir / Path(avatar_url).name

        # Checked again in the same statement: an avatar the user uploaded
        # while this one was downloading must win.
        result = db.execute(
            update(User)
            .where(User.id == user_id, User.avatar_url.is_(None))
            .values(avatar_url=avatar_url)
        )
        db.commit()
        if result.rowcount:
            unrecorded_path = None
    except Exception:
        logger.warning("Avatar import failed", exc_info=True)
        try:
            db.rollback()
        except Exception:
            logger.warning("Rollback after avatar import failed", exc_info=True)
    finally:
        for path in (temp_path, unrecorded_path):
            if path is None:
                continue
            try:
                path.unlink(missing_ok=True)
            except OSError:
                logger.warning("Could not remove an avatar file", exc_info=True)
