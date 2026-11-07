#!/usr/bin/env python3
"""The attacks a compromised bot can try on heal.sh's files, run for real in a temp folder."""

import json
import os
import tempfile
from pathlib import Path

from heal_files import main, read_request, write_result


GOOD = {"shortcode": "DdG5ctQhWco", "reason": "auth", "requested_at": 1793000000}


def refused(path):
    try:
        read_request(str(path))
    except (OSError, ValueError, KeyError, TypeError):
        return True
    return False


with tempfile.TemporaryDirectory() as folder:
    data = Path(folder) / "data"
    data.mkdir()
    request, result = data / "igembed.heal", data / "igembed.heal.result"
    uid = os.getuid()

    request.write_text(json.dumps(GOOD))
    assert read_request(str(request)) == ("DdG5ctQhWco", "auth", 1793000000)

    # A newline in reason can't forge log lines; a bad shortcode can't steer the probe URL.
    request.write_text(json.dumps(dict(GOOD, reason="auth\n2026-01-01T00:00:00Z forged\x1b[0m" + "x" * 500)))
    reason = read_request(str(request))[1]
    assert "\n" not in reason and "\x1b" not in reason and len(reason) == 200, reason
    for bad in ("../../etc", "a/b", "a b", "", "x" * 65, None, 5):
        request.write_text(json.dumps(dict(GOOD, shortcode=bad)))
        assert refused(request), bad
    for bad in ("1", None, True, [1]):
        request.write_text(json.dumps(dict(GOOD, requested_at=bad)))
        assert refused(request), bad
    for bad in ("[]", "{", '{"shortcode": "abc"}', "\xff"):
        request.write_text(bad, encoding="latin-1")
        assert refused(request), bad

    # A link to a host file must not be read, even when that file holds a valid request.
    secret = Path(folder) / "host-file"
    secret.write_text(json.dumps(GOOD))
    request.unlink()
    request.symlink_to(secret)
    assert refused(request)
    request.unlink()
    os.mkfifo(request)
    assert refused(request)  # O_NONBLOCK: a FIFO must not hang the healer
    request.unlink()
    request.mkdir()
    assert refused(request)
    request.rmdir()

    # A link planted at the result path is replaced; the host file behind it never changes.
    target = Path(folder) / "authorized_keys"
    target.write_text("original\n")
    result.symlink_to(target)
    write_result(str(result), uid, 1793000000, True, "cookies", "ok\nline")
    assert target.read_text() == "original\n"
    assert not result.is_symlink()
    written = json.loads(result.read_text())
    assert written["requested_at"] == 1793000000 and written["healed"] is True
    assert written["detail"] == "ok\nline" and result.stat().st_mode & 0o777 == 0o644

    # A failed write leaves no temp file behind.
    result.unlink()
    result.mkdir()
    assert main(["write", str(result), str(uid), "1", "false", "none", "x"]) == 1
    assert [p.name for p in data.iterdir()] == ["igembed.heal.result"], list(data.iterdir())

    assert main(["read", str(data / "absent")]) == 1
    assert main(["nonsense"]) == 1

print("heal_files tests passed")
