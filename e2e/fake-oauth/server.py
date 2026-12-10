"""
A tiny fake GitHub for the e2e tests (standard library only, no state).

The browser is sent to GET /authorize, where the test types an email and
presses "Authorize" or "Cancel". POST /authorize redirects back to the app with
a `code`, which is also the access token: the email, urlsafe-base64 encoded.
POST /token, GET /user and GET /user/emails read the email back out of it.
PKCE parameters and client credentials are ignored.
"""

import base64
import binascii
import hashlib
import html
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

PORT = 9400

AUTHORIZE_PAGE = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>Fake GitHub</title>
  </head>
  <body>
    <main>
      <h1>Fake GitHub</h1>
      <form method="post" action="/authorize">
        <input type="hidden" name="redirect_uri" value="{redirect_uri}">
        <input type="hidden" name="state" value="{state}">
        <p>
          <label for="email">Email</label>
          <input id="email" name="email" type="email" required>
        </p>
        <button type="submit" name="action" value="authorize">Authorize</button>
        <button type="submit" name="action" value="cancel" formnovalidate>Cancel</button>
      </form>
    </main>
  </body>
</html>
"""


def encode_email(email: str) -> str:
    return base64.urlsafe_b64encode(email.encode()).decode().rstrip("=")


def decode_email(token: str) -> str | None:
    """The email a code or token carries, or None if it is not one of ours."""
    try:
        padded = token + "=" * (-len(token) % 4)
        email = base64.urlsafe_b64decode(padded.encode()).decode()
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    return email if "@" in email else None


def user_id(email: str) -> int:
    """A stable positive id of the email (not hash(): that is randomised)."""
    return int.from_bytes(hashlib.sha256(email.encode()).digest()[:6], "big") + 1


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        # One short line on stderr; the query string (state, code) stays out
        path = urlsplit(self.path).path
        if path != "/health":  # the healthcheck would fill the log
            sys.stderr.write(f"fake-oauth: {self.command} {path}\n")

    def _send(self, status: int, body: bytes, content_type: str, **headers: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: object) -> None:
        self._send(status, json.dumps(payload).encode(), "application/json")

    def _form(self) -> dict[str, str]:
        length = int(self.headers.get("Content-Length") or 0)
        fields = parse_qs(self.rfile.read(length).decode(), keep_blank_values=True)
        return {name: values[0] for name, values in fields.items()}

    def _email_of_bearer(self) -> str | None:
        scheme, _, token = self.headers.get("Authorization", "").partition(" ")
        if scheme.lower() not in ("bearer", "token") or not token:
            return None
        return decode_email(token.strip())

    def do_GET(self) -> None:
        parts = urlsplit(self.path)
        if parts.path == "/health":
            self._json(200, {"status": "ok"})
        elif parts.path == "/authorize":
            query = {k: v[0] for k, v in parse_qs(parts.query).items()}
            page = AUTHORIZE_PAGE.format(
                redirect_uri=html.escape(query.get("redirect_uri", ""), quote=True),
                state=html.escape(query.get("state", ""), quote=True),
            )
            self._send(200, page.encode(), "text/html; charset=utf-8")
        elif parts.path in ("/user", "/user/emails"):
            email = self._email_of_bearer()
            if email is None:
                self._json(401, {"message": "Bad credentials"})
            elif parts.path == "/user":
                self._json(
                    200,
                    {
                        "id": user_id(email),
                        "login": email.split("@")[0],
                        "name": email.split("@")[0],
                        "avatar_url": None,
                    },
                )
            else:
                self._json(
                    200, [{"email": email, "primary": True, "verified": True}]
                )
        else:
            self._json(404, {"message": "Not Found"})

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path == "/authorize":
            self._authorize()
        elif path == "/token":
            code = self._form().get("code", "")
            if decode_email(code) is None:
                self._json(400, {"error": "bad_verification_code"})
            else:
                self._json(200, {"access_token": code, "token_type": "bearer"})
        else:
            self._json(404, {"message": "Not Found"})

    def _authorize(self) -> None:
        form = self._form()
        redirect_uri = form.get("redirect_uri", "")
        if urlsplit(redirect_uri).scheme not in ("http", "https"):
            self._json(400, {"error": "invalid redirect_uri"})
            return
        params = {"state": form.get("state", "")}
        email = form.get("email", "").strip()
        if form.get("action") == "cancel" or not email:
            params["error"] = "access_denied"
        else:
            params["code"] = encode_email(email)
        separator = "&" if urlsplit(redirect_uri).query else "?"
        self._send(
            303, b"", "text/plain", Location=f"{redirect_uri}{separator}{urlencode(params)}"
        )


if __name__ == "__main__":
    print(f"fake-oauth: listening on :{PORT}", file=sys.stderr, flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
