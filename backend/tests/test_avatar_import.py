"""
Tests for importing a provider's avatar (services/avatar_service.py).

The URL comes from a third party. Every request goes to an
httpx2.MockTransport: nothing here reaches the network.
"""

import gzip
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import anyio
import httpx2
import pytest
from sqlalchemy.orm import Session

from models.user import User
from services import avatar_service

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
GITHUB_URL = "https://avatars.githubusercontent.com/u/1?v=4"
Handler = Callable[[httpx2.Request], httpx2.Response]


def png_of_size(size: int) -> bytes:
    """Bytes with a valid PNG signature, so only the size can reject them."""
    return PNG + b"\x00" * (size - len(PNG))


async def in_chunks(body: bytes, size: int = 64 * 1024) -> AsyncIterator[bytes]:
    """A body without a Content-Length, delivered piece by piece."""
    for start in range(0, len(body), size):
        yield body[start : start + size]


@pytest.fixture(autouse=True)
def upload_dir(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setattr(avatar_service, "UPLOAD_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def serve(monkeypatch) -> Callable[[Handler], list[httpx2.Request]]:
    """Answer downloads with `handler`; returns the log of requests made."""

    def install(handler: Handler) -> list[httpx2.Request]:
        requests: list[httpx2.Request] = []

        def record(request: httpx2.Request) -> httpx2.Response:
            requests.append(request)
            return handler(request)

        monkeypatch.setattr(
            avatar_service,
            "_http_client",
            lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(record)),
        )
        return requests

    return install


def image(body: bytes = PNG) -> Handler:
    return lambda request: httpx2.Response(200, content=in_chunks(body))


def stored_files(upload_dir: Path) -> list[Path]:
    return [path for path in upload_dir.rglob("*") if path.is_file()]


def test_http_client_has_a_timeout_and_follows_no_redirects():
    client = avatar_service._http_client()

    assert client.follow_redirects is False
    assert client.timeout == httpx2.Timeout(5.0)


@pytest.mark.parametrize(
    ("prefix", "extension"),
    [
        (PNG, ".png"),
        (b"\xff\xd8\xff\xe0", ".jpg"),
        (b"GIF87a", ".gif"),
        (b"GIF89a", ".gif"),
        (b"RIFF\x00\x00\x00\x00WEBP", ".webp"),
        (b"<svg xmlns=", None),
        (b"", None),
    ],
)
def test_sniff_image_extension(prefix: bytes, extension: str | None):
    assert avatar_service.sniff_image_extension(prefix) == extension


class TestDownloadAvatar:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "url",
        [
            GITHUB_URL,
            "https://avatars.githubusercontent.com:443/u/1",
            "https://lh3.googleusercontent.com/a/abc=s96-c",
            "https://lh6.googleusercontent.com/a/abc",
        ],
    )
    async def test_downloads_from_allowed_hosts(self, serve, url: str):
        requests = serve(image())

        assert await avatar_service.download_avatar(url) == PNG
        assert len(requests) == 1

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "url",
        [
            "http://avatars.githubusercontent.com/u/1",
            "https://evil.com/a.png",
            "https://lh3.googleusercontent.com.evil.com/a",
            "https://evil.com/https://avatars.githubusercontent.com/u/1",
            "https://avatars.githubusercontent.com@evil.com/a",
            "https://avatars.githubusercontent.com\\@evil.com/a",
            "https://user@avatars.githubusercontent.com/u/1",
            "https://user:secret@lh3.googleusercontent.com/a",
            "https://avatars.githubusercontent.com:8443/u/1",
            "https://lh3.googleusercontent.com:80/a",
            "https://avatars.githubusercontent.com./u/1",
            "https://evil.avatars.githubusercontent.com/u/1",
            "https://lh2.googleusercontent.com/a",
            "https://lh7.googleusercontent.com/a",
            "https://lh33.googleusercontent.com/a",
            "https://lh3xgoogleusercontent.com/a",
            "https://127.0.0.1/a",
            "//avatars.githubusercontent.com/u/1",
            "https://avatars.githubusercontent.com\n/u/1",
            "https://[::1/a",
            "not a url",
            "",
        ],
    )
    async def test_refuses_other_urls_without_a_request(self, serve, url: str):
        requests = serve(image())

        assert await avatar_service.download_avatar(url) is None
        assert requests == []

    @pytest.mark.asyncio
    async def test_does_not_follow_a_redirect(self, serve):
        requests = serve(
            lambda request: httpx2.Response(
                302,
                headers={"Location": "https://evil.com/a.png"},
                content=in_chunks(PNG),
            )
        )

        assert await avatar_service.download_avatar(GITHUB_URL) is None
        assert len(requests) == 1

    @pytest.mark.asyncio
    @pytest.mark.parametrize("status_code", [204, 206, 404, 500])
    async def test_refuses_any_status_but_200(self, serve, status_code: int):
        serve(lambda request: httpx2.Response(status_code, content=in_chunks(PNG)))

        assert await avatar_service.download_avatar(GITHUB_URL) is None

    @pytest.mark.asyncio
    async def test_accepts_a_body_of_exactly_the_limit(self, serve):
        body = png_of_size(avatar_service.MAX_FILE_SIZE)
        serve(image(body))

        assert await avatar_service.download_avatar(GITHUB_URL) == body

    @pytest.mark.asyncio
    async def test_refuses_a_body_one_byte_over_the_limit(self, serve):
        serve(image(png_of_size(5 * 1024 * 1024 + 1)))

        assert await avatar_service.download_avatar(GITHUB_URL) is None

    @pytest.mark.asyncio
    async def test_stops_reading_at_the_limit(self, serve):
        sent = []

        async def endless() -> AsyncIterator[bytes]:
            # Bounded, so a missing limit fails the test instead of hanging it
            while len(sent) < 1000:
                sent.append(None)
                yield b"\x00" * (1024 * 1024)

        serve(lambda request: httpx2.Response(200, content=endless()))

        assert await avatar_service.download_avatar(GITHUB_URL) is None
        assert len(sent) == 6

    @pytest.mark.asyncio
    async def test_refuses_a_compressed_body(self, serve):
        """Decompression would let a small answer grow far past the limit."""
        requests = serve(
            lambda request: httpx2.Response(
                200,
                headers={"Content-Encoding": "gzip"},
                content=in_chunks(gzip.compress(PNG)),
            )
        )

        assert await avatar_service.download_avatar(GITHUB_URL) is None
        assert requests[0].headers["Accept-Encoding"] == "identity"

    @pytest.mark.asyncio
    async def test_gives_up_on_a_timeout(self, serve):
        def time_out(request: httpx2.Request) -> httpx2.Response:
            raise httpx2.ReadTimeout("timed out", request=request)

        serve(time_out)

        assert await avatar_service.download_avatar(GITHUB_URL) is None

    @pytest.mark.asyncio
    async def test_gives_up_on_a_slow_drip(self, serve, monkeypatch):
        """Each piece arrives in time, but the whole download has a deadline."""
        assert avatar_service.DOWNLOAD_DEADLINE_SECONDS == 10.0
        monkeypatch.setattr(avatar_service, "DOWNLOAD_DEADLINE_SECONDS", 0.1)

        async def drip() -> AsyncIterator[bytes]:
            yield PNG
            for _ in range(100):
                await anyio.sleep(0.02)
                yield b"\x00"

        serve(lambda request: httpx2.Response(200, content=drip()))

        assert await avatar_service.download_avatar(GITHUB_URL) is None


class TestImportAvatar:
    @pytest.mark.asyncio
    async def test_stores_the_image_and_sets_the_avatar(
        self, serve, test_db: Session, test_user, upload_dir: Path
    ):
        serve(image())

        await avatar_service.import_avatar(test_db, test_user, GITHUB_URL)

        test_db.rollback()  # only a committed value survives this
        assert test_user.avatar_url.startswith(f"/uploads/{test_user.id}/")
        assert test_user.avatar_url.endswith(".png")
        (stored,) = stored_files(upload_dir)
        assert (
            stored == upload_dir / str(test_user.id) / Path(test_user.avatar_url).name
        )
        assert stored.read_bytes() == PNG

    @pytest.mark.asyncio
    async def test_keeps_an_existing_avatar_without_a_request(
        self, serve, test_db: Session, test_user, upload_dir: Path
    ):
        test_user.avatar_url = "/uploads/1/own.png"
        test_db.commit()
        requests = serve(image())

        await avatar_service.import_avatar(test_db, test_user, GITHUB_URL)

        assert test_user.avatar_url == "/uploads/1/own.png"
        assert requests == []
        assert stored_files(upload_dir) == []

    @pytest.mark.asyncio
    @pytest.mark.parametrize("url", [None, ""])
    async def test_without_a_url_does_nothing(
        self, serve, test_db: Session, test_user, url: str | None
    ):
        requests = serve(image())

        await avatar_service.import_avatar(test_db, test_user, url)

        assert test_user.avatar_url is None
        assert requests == []

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "handler",
        [
            image(b"<html>not an image</html>"),
            lambda request: httpx2.Response(500),
        ],
        ids=["not-an-image", "server-error"],
    )
    async def test_a_failed_download_saves_nothing(
        self,
        serve,
        test_db: Session,
        test_user,
        upload_dir: Path,
        handler: Handler,
    ):
        serve(handler)

        await avatar_service.import_avatar(test_db, test_user, GITHUB_URL)

        assert test_user.avatar_url is None
        assert stored_files(upload_dir) == []

    @pytest.mark.asyncio
    async def test_holds_no_transaction_during_the_download(
        self, test_db: Session, test_user, monkeypatch
    ):
        """A slow download must not keep a pooled connection busy."""
        test_db.commit()  # as the caller leaves it: reading the user begins anew
        seen: list[bool] = []

        async def download(url: str) -> bytes:
            seen.append(test_db.in_transaction())
            return PNG

        monkeypatch.setattr(avatar_service, "download_avatar", download)

        await avatar_service.import_avatar(test_db, test_user, GITHUB_URL)

        assert seen == [False]
        assert test_user.avatar_url.endswith(".png")

    @pytest.mark.asyncio
    async def test_never_overwrites_an_avatar_set_during_the_download(
        self, serve, test_db: Session, test_user, upload_dir: Path
    ):
        def upload_meanwhile(request: httpx2.Request) -> httpx2.Response:
            with Session(test_db.get_bind()) as other:
                other.get(User, test_user.id).avatar_url = "/uploads/1/own.png"
                other.commit()
            return httpx2.Response(200, content=in_chunks(PNG))

        serve(upload_meanwhile)

        await avatar_service.import_avatar(test_db, test_user, GITHUB_URL)

        test_db.expire_all()
        assert test_user.avatar_url == "/uploads/1/own.png"
        assert stored_files(upload_dir) == []

    @pytest.mark.asyncio
    async def test_a_failed_commit_leaves_no_file_and_does_not_raise(
        self, serve, test_db: Session, test_user, upload_dir: Path, monkeypatch
    ):
        serve(image())

        def fail() -> None:
            raise RuntimeError("database is gone")

        monkeypatch.setattr(test_db, "commit", fail)

        await avatar_service.import_avatar(test_db, test_user, GITHUB_URL)

        assert test_user.avatar_url is None  # rolled back
        assert stored_files(upload_dir) == []

    @pytest.mark.asyncio
    async def test_a_failed_write_does_not_raise(
        self, serve, test_db: Session, test_user, upload_dir: Path, monkeypatch
    ):
        serve(image())

        def fail(*args) -> str:
            raise OSError("disk full")

        monkeypatch.setattr(avatar_service, "store_avatar", fail)

        await avatar_service.import_avatar(test_db, test_user, GITHUB_URL)

        assert test_user.avatar_url is None
        assert stored_files(upload_dir) == []
