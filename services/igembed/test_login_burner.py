#!/usr/bin/env python3

import json
import os
import sys
import tempfile
from io import BytesIO
from pathlib import Path
from unittest import mock

import export_cookies
from export_cookies import burner_cookies
from login_burner import url_failure, username_matches


assert username_matches("Burner.Name", "burner.name")
assert not username_matches("someone_else", "burner.name")
assert url_failure("https://www.instagram.com/challenge/123/") == "instagram wants a challenge or 2FA"
assert url_failure("https://www.instagram.com/accounts/two_factor/") == "instagram wants a challenge or 2FA"
assert url_failure("https://www.instagram.com/auth_platform/codeentry/?apc=x") == "instagram wants a challenge or 2FA"
assert url_failure("https://www.instagram.com/accounts/login/") is None


BURNER = "1234567890"


def jar(user_id, session=True):
    cookies = [{"name": "csrftoken", "value": "c", "domain": ".instagram.com"}]
    if session:
        cookies.append({"name": "sessionid", "value": "s", "domain": ".instagram.com"})
    if user_id:
        cookies.append({"name": "ds_user_id", "value": user_id, "domain": ".instagram.com"})
    return cookies


def refusal(cookies, burner_id):
    try:
        burner_cookies(cookies, burner_id)
    except RuntimeError as exc:
        return str(exc)
    return None


assert refusal(jar(BURNER), BURNER) is None
assert len(burner_cookies(jar(BURNER) + [{"name": "x", "domain": ".example.com"}], BURNER)) == 3
assert "another Instagram account" in refusal(jar("999"), BURNER)
assert "another Instagram account" in refusal(jar(None), BURNER)
assert "another Instagram account" in refusal(jar(BURNER) + jar("999"), BURNER)
assert "IG_BURNER_ID is not set" in refusal(jar(BURNER), "")
# heal.sh matches this exact text before it will attempt a login, so a wrong account must never produce it.
assert refusal(jar(BURNER, session=False), BURNER) == "burner is not logged in"
assert refusal(jar(None, session=False), "") == "burner is not logged in"


def run_export(cookies, burner_id):
    """main() against a fake CDP endpoint; returns its exit code and the cookie file, if any."""
    class Socket:
        def send(self, _message):
            pass

        def recv(self):
            return json.dumps({"id": 1, "result": {"cookies": cookies}})

        def close(self):
            pass

    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "cookies.txt.new"
        version = BytesIO(json.dumps({"webSocketDebuggerUrl": "ws://test"}).encode())
        with mock.patch.object(sys, "argv", ["export_cookies.py", "9222", str(out)]), \
                mock.patch.dict(os.environ, {"IG_BURNER_ID": burner_id}), \
                mock.patch.object(export_cookies.urllib.request, "urlopen", return_value=version), \
                mock.patch.object(export_cookies.websocket, "create_connection", return_value=Socket()):
            code = export_cookies.main()
        return code, out.read_text() if out.exists() else None


code, written = run_export(jar(BURNER), BURNER)
assert code == 0 and "sessionid" in written
code, written = run_export(jar("999"), BURNER)
assert code == 1 and written is None, "a wrong-account session must never reach the file"
print("login and export tests passed")
