"""
Tests for email rendering (templates, translations) and the account language
the emails are sent in.
"""

import re

import pytest
from fastapi.testclient import TestClient

from models.user import User
from services import email_service
from services.email_service import TRANSLATIONS, format_hours, render_email

TEMPLATES = [
    "account_deletion",
    "email_verification",
    "finish_sign_up",
    "password_reset",
    "provider_connected",
    "reminder",
    "set_password",
]
LANGUAGES = ["en", "pl"]
ACTION_URL = "http://localhost:4200/reset-password/abc_DEF-123"


def _render(template: str, lang: str, to_email: str = "user@example.com"):
    return render_email(
        template,
        lang,
        to_email,
        action_url=ACTION_URL,
        duration=format_hours(lang, 24),
        task_title="Buy milk",
        due_text="Due today",
        provider="GitHub",
        removed="",
        removes="",
    )


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("template", TEMPLATES)
def test_render_email(template: str, lang: str):
    """Every email renders in every language with its link and no leftovers."""
    subject, html, text = _render(template, lang)

    assert subject == TRANSLATIONS[lang][template]["subject"]
    assert f'<html lang="{lang}"' in html
    assert TRANSLATIONS[lang][template]["title"] in html
    assert f'href="{ACTION_URL}"' in html
    assert ACTION_URL in text
    assert "user@example.com" in html and "user@example.com" in text
    for body in (html, text):
        # Unfilled {placeholders} from the translation files.
        assert not re.search(r"\{[a-z_]+\}", body)


def test_render_email_unknown_language_falls_back_to_english():
    subject, html, _ = _render("password_reset", "de")

    assert subject == TRANSLATIONS["en"]["password_reset"]["subject"]
    assert '<html lang="en"' in html


@pytest.mark.parametrize("lang", LANGUAGES)
def test_provider_connected_lists_disconnected_providers(monkeypatch, lang: str):
    messages: list[tuple[str, str, str]] = []

    def fake_send(to_email, subject, html_content, text_content=None):
        messages.append((to_email, html_content, text_content))
        return True

    monkeypatch.setattr(email_service, "send_email", fake_send)
    monkeypatch.setattr(email_service, "FRONTEND_URL", "http://localhost:4200")
    texts = TRANSLATIONS[lang]["provider_connected"]

    assert email_service.send_provider_connected_email(
        "user@example.com", "Google", "GitHub", lang
    )
    assert email_service.send_provider_connected_email(
        "user@example.com", "Google", "", lang
    )

    (to_email, html, text), (_, html_without, text_without) = messages
    assert to_email == "user@example.com"
    settings = "http://localhost:4200/todos?settings=accounts"
    assert f'href="{settings}"' in html and settings in text
    for body in (html, text):
        assert texts["message"].format(provider="Google") in body
        assert texts["removed_text"].format(removed="GitHub") in body
    for body in (html_without, text_without):
        assert texts["removed_text"].format(removed="") not in body


@pytest.mark.parametrize("lang", LANGUAGES)
def test_set_password_says_what_it_disconnects(monkeypatch, lang: str):
    messages: list[tuple[str, str]] = []

    def fake_send(to_email, subject, html_content, text_content=None):
        messages.append((html_content, text_content))
        return True

    monkeypatch.setattr(email_service, "send_email", fake_send)
    monkeypatch.setattr(email_service, "FRONTEND_URL", "http://localhost:4200")
    texts = TRANSLATIONS[lang]["set_password"]

    assert email_service.send_set_password_email(
        "user@example.com", "tok-1", 1, "Google, GitHub", lang
    )
    assert email_service.send_set_password_email(
        "user@example.com", "tok-1", 1, "", lang
    )

    (html, text), (html_without, text_without) = messages
    link = "http://localhost:4200/reset-password/tok-1"
    for body in (html, text, html_without, text_without):
        assert link in body
    for body in (html, text):
        assert texts["removes_text"].format(removes="Google, GitHub") in body
    for body in (html_without, text_without):
        assert texts["removes_text"].split("{removes}")[0] not in body


@pytest.mark.parametrize("lang", LANGUAGES)
def test_account_deletion_links_to_the_confirmation_page(monkeypatch, lang: str):
    messages: list[tuple[str, str]] = []

    def fake_send(to_email, subject, html_content, text_content=None):
        messages.append((html_content, text_content))
        return True

    monkeypatch.setattr(email_service, "send_email", fake_send)
    monkeypatch.setattr(email_service, "FRONTEND_URL", "http://localhost:4200")

    assert email_service.send_account_deletion_email(
        "user@example.com", "tok-2", 1, lang
    )

    (html, text) = messages[0]
    link = "http://localhost:4200/delete-account/tok-2"
    assert f'href="{link}"' in html and link in text
    assert format_hours(lang, 1) in html and format_hours(lang, 1) in text


def test_render_email_escapes_html():
    _, html, _ = _render("password_reset", "en", to_email="<b>x</b>@example.com")

    assert "<b>x</b>" not in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html


@pytest.mark.parametrize("lang", LANGUAGES)
def test_translations_have_the_same_keys(lang: str):
    """Each language defines every email text the English file does."""
    for category, texts in TRANSLATIONS["en"].items():
        if category == "units":
            continue
        assert set(TRANSLATIONS[lang][category]) == set(texts), category


@pytest.mark.parametrize(
    ("lang", "count", "expected"),
    [
        ("en", 1, "1 hour"),
        ("en", 24, "24 hours"),
        ("pl", 1, "1 godzinę"),
        ("pl", 2, "2 godziny"),
        ("pl", 5, "5 godzin"),
        ("pl", 12, "12 godzin"),
        ("pl", 22, "22 godziny"),
        ("pl", 24, "24 godziny"),
    ],
)
def test_format_hours(lang: str, count: int, expected: str):
    assert format_hours(lang, count) == expected


class TestAccountLanguage:
    """The account language is set at sign-up and used for its emails."""

    @pytest.fixture
    def sent(self, monkeypatch):
        """Captures emails instead of sending them."""
        messages: list[dict] = []

        def fake_send(to_email, subject, html_content, text_content=None):
            messages.append({"to": to_email, "subject": subject, "html": html_content})
            return True

        monkeypatch.setattr(email_service, "send_email", fake_send)
        return messages

    def test_register_stores_language_and_sends_email_in_it(
        self, client: TestClient, test_db, sent
    ):
        response = client.post(
            "/auth/register",
            json={
                "email": "pl@example.com",
                "password": "Securepass123!",
                "language": "pl",
            },
        )

        assert response.status_code == 201
        assert response.json()["language"] == "pl"
        user = test_db.query(User).filter(User.email == "pl@example.com").first()
        assert user.language == "pl"
        assert sent[0]["subject"] == TRANSLATIONS["pl"]["email_verification"]["subject"]
        assert "/verify-email/" in sent[0]["html"]

    def test_register_without_language_defaults_to_english(
        self, client: TestClient, sent
    ):
        response = client.post(
            "/auth/register",
            json={"email": "en@example.com", "password": "Securepass123!"},
        )

        assert response.status_code == 201
        assert response.json()["language"] == "en"
        assert sent[0]["subject"] == TRANSLATIONS["en"]["email_verification"]["subject"]

    def test_register_rejects_unknown_language(self, client: TestClient):
        response = client.post(
            "/auth/register",
            json={
                "email": "de@example.com",
                "password": "Securepass123!",
                "language": "de",
            },
        )

        assert response.status_code == 422

    def test_password_reset_email_uses_account_language(
        self, client: TestClient, test_db, test_user, sent
    ):
        test_user.language = "pl"
        test_db.commit()

        response = client.post("/auth/forgot-password", json={"email": test_user.email})

        assert response.status_code == 200
        assert sent[0]["subject"] == TRANSLATIONS["pl"]["password_reset"]["subject"]
        assert "1 godzinę" in sent[0]["html"]


@pytest.mark.parametrize("use_mailhog", [True, False])
def test_smtp_connections_have_a_timeout(monkeypatch, use_mailhog):
    """A hung mail server must not block the caller forever."""
    connections: list[dict] = []

    class FakeSMTP:
        def __init__(self, host, port, **kwargs):
            connections.append(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def __getattr__(self, name):
            return lambda *args, **kwargs: None

    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(email_service, "USE_MAILHOG", use_mailhog)

    assert email_service.send_email("user@example.com", "Subject", "<p>x</p>")

    assert connections == [{"timeout": email_service.SMTP_TIMEOUT_SECONDS}]
