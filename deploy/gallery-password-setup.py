#!/usr/bin/env python3
"""Single-use password setup and reset for the static character gallery. No external packages."""
import base64
import hashlib
import hmac
import os
import re
import subprocess
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

PATH = "/bot/gallery-setup"
ORIGIN = "https://aipartner.co.za"
AUTH = Path("/var/lib/partner-bot-gallery-auth/access.htpasswd")
PENDING = b"# setup pending\n"
JS = """const token=location.hash.slice(1);
if(/^[a-f0-9]{48}$/.test(token)){
  document.getElementById('setup-token').value=token;
  document.getElementById('setup-form').hidden=false;
  document.getElementById('help').hidden=true;
  history.replaceState(null,'',location.pathname);
}"""
JS_HASH = base64.b64encode(hashlib.sha256(JS.encode()).digest()).decode()
CSS = """:root{color-scheme:light}*{box-sizing:border-box}html{-webkit-user-select:none;user-select:none}body{margin:0;background:#f7f5ee;color:#222a22;font:1rem/1.55 system-ui,sans-serif}main{width:min(30rem,100% - 2rem);margin:clamp(1.5rem,8vw,5rem) auto}h1{font:2.1rem/1.15 Georgia,serif}label{display:block;font-weight:600;margin-top:1rem}input,button{font:inherit;width:100%;min-height:3rem;padding:.55rem .75rem;border-radius:.35rem}input{border:1px solid #777d74;background:#fffefa;color:#222a22;-webkit-user-select:text;user-select:text}button{margin-top:1rem;background:#285b43;color:white;border:0;cursor:pointer}a{color:#285b43}:focus-visible{outline:2px solid #285b43;outline-offset:3px}"""
FORM = f"""<h1>Set your gallery password</h1>
<p id="help">Open the complete one-time setup link to continue.</p>
<noscript><p>JavaScript is needed to read the one-time link. Enable it, then reopen the link.</p></noscript>
<form id="setup-form" method="post" action="{PATH}" hidden>
<p>Sign-in username: <strong>wes</strong>.</p>
<p id="rules">Use a fresh, unique password of 14–64 characters. Use letters, digits or symbols, without spaces. A password manager can generate and save this for you.</p>
<input id="setup-token" name="token" type="hidden">
<label for="password">New password</label>
<input id="password" name="password" type="password" autocomplete="new-password" minlength="14" maxlength="64" pattern="[!-~]{{14,64}}" aria-describedby="rules" required>
<label for="confirm">Confirm password</label>
<input id="confirm" name="confirm" type="password" autocomplete="new-password" minlength="14" maxlength="64" required>
<button type="submit">Set password</button>
</form><script>{JS}</script>"""
BACK = "<p>Reopen your original setup link to try again.</p>"


class SetupServer(HTTPServer):
    def __init__(self, address: tuple[str, int], digest: str, expected_auth: str, expires_at: int):
        super().__init__(address, Handler)
        self.digest = digest
        self.expected_auth = expected_auth
        self.expires_at = expires_at
        self.completed = False

    def available(self):
        if self.completed or time.time() >= self.expires_at:
            return False
        try:
            current = hashlib.sha256(AUTH.read_bytes()).hexdigest()
        except OSError:
            return False
        return hmac.compare_digest(current, self.expected_auth)


class Handler(BaseHTTPRequestHandler):
    @property
    def setup_server(self):
        assert isinstance(self.server, SetupServer)
        return self.server

    def setup(self):
        self.request.settimeout(7)
        super().setup()

    def log_message(self, *args):
        pass

    def respond(self, status, body):
        page = ("<!doctype html><html lang='en'><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width, initial-scale=1'>"
                f"<title>Gallery password setup</title><style>{CSS}</style>"
                f"<main>{body}</main></html>").encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Content-Security-Policy", "default-src 'none'; "
                         f"script-src 'sha256-{JS_HASH}'; style-src 'unsafe-inline'; "
                         "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(page)

    def do_GET(self):
        if self.path != PATH or not self.setup_server.available():
            return self.respond(404, "<h1>Setup unavailable</h1>")
        self.respond(200, FORM)

    do_HEAD = do_GET

    def do_POST(self):
        if self.path != PATH or not self.setup_server.available():
            return self.respond(404, "<h1>Setup unavailable</h1>")
        if self.headers.get("Origin") != ORIGIN:
            return self.respond(403, "<h1>Setup request not accepted</h1>" + BACK)
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            return self.respond(415, "<h1>Unsupported submission</h1>" + BACK)
        try:
            length = int(self.headers.get("Content-Length", ""))
            if not 1 <= length <= 1024:
                raise ValueError
            fields = parse_qs(self.rfile.read(length).decode("ascii"), strict_parsing=True,
                              max_num_fields=3, errors="strict")
            token, = fields["token"]
            password, = fields["password"]
            confirm, = fields["confirm"]
        except (KeyError, ValueError, TimeoutError):
            return self.respond(400, "<h1>Incomplete submission</h1>" + BACK)
        digest = hashlib.sha256(token.encode()).hexdigest()
        if not hmac.compare_digest(digest, self.setup_server.digest):
            return self.respond(404, "<h1>Setup link not valid</h1>" + BACK)
        if not re.fullmatch(r"[!-~]{14,64}", password) or confirm != password:
            return self.respond(400, "<h1>Check both password fields</h1>"
                                "<p>Use 14–64 characters without spaces and enter the same password twice.</p>" + BACK)
        try:
            hashed = subprocess.run(["/usr/bin/htpasswd", "-niB", "-C", "10", "wes"],
                                    input=(password + "\n").encode(), capture_output=True,
                                    timeout=8, check=True).stdout.strip()
            if not re.fullmatch(rb"wes:\$2[aby]\$10\$[./A-Za-z0-9]{53}", hashed):
                raise OSError("Unexpected hash output")
            with tempfile.NamedTemporaryFile(dir=AUTH.parent, delete=False) as temp:
                name = temp.name
                try:
                    temp.write(hashed + b"\n")
                    temp.flush()
                    os.fsync(temp.fileno())
                    if not self.setup_server.available():
                        return self.respond(404, "<h1>Setup unavailable</h1>")
                    os.replace(name, AUTH)
                finally:
                    Path(name).unlink(missing_ok=True)
        except (OSError, subprocess.SubprocessError):
            return self.respond(500, "<h1>Password could not be saved</h1>" + BACK)
        self.setup_server.completed = True
        self.respond(200, '<h1>Password set</h1><p>Use username <strong>wes</strong> and your new password to sign in.</p><p><a href="/bot/gallery/">Open the character gallery</a></p>')


def main():
    credential = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "setup-digest"
    digest, expected_auth, expires_at = credential.read_text().splitlines()
    if not all(re.fullmatch(r"[a-f0-9]{64}", item) for item in (digest, expected_auth)):
        raise SystemExit("Invalid setup configuration")
    ready = Path(os.environ["RUNTIME_DIRECTORY"]) / "available"
    with SetupServer(("127.0.0.1", 8976), digest, expected_auth, int(expires_at)) as server:
        server.timeout = 2
        if not server.available():
            raise SystemExit("Setup unavailable")
        ready.touch()
        try:
            while server.available():
                server.handle_request()
        finally:
            ready.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
