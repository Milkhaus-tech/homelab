#!/usr/bin/env python3
"""heal.sh's only access to the bot's data folder, which the bot container can rewrite.

heal.sh runs as root, so nothing here follows a link or trusts a field.
  heal_files.py read <request>    prints shortcode, reason and requested_at, one per line
  heal_files.py write <result> <uid> <requested_at> <healed> <action> <detail>
"""

import json
import os
import re
import stat
import sys
import tempfile
import time


MAX_REQUEST = 65536


def read_request(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("not a regular file")
        request = json.loads(os.read(fd, MAX_REQUEST))
    finally:
        os.close(fd)
    shortcode, reason, requested_at = request["shortcode"], request["reason"], request["requested_at"]
    if not isinstance(shortcode, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", shortcode):
        raise ValueError("bad shortcode")
    if type(requested_at) is not int:
        raise ValueError("bad requested_at")
    return shortcode, re.sub(r"[^\x20-\x7e]", "?", str(reason))[:200], requested_at


def write_result(path, uid, requested_at, healed, action, detail):
    """mkstemp can't land on a planted link, and the rename replaces a link instead of following it."""
    payload = json.dumps({
        "requested_at": requested_at, "healed": healed, "action": action,
        "detail": detail, "finished_at": int(time.time()),
    }, separators=(",", ":"))
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".heal-result-")
    try:
        os.fchown(fd, uid, uid)
        os.fchmod(fd, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as result:
            result.write(payload + "\n")
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def main(args):
    try:
        if args[0] == "read":
            print(*read_request(args[1]), sep="\n")
        elif args[0] == "write":
            path, uid, requested_at, healed, action, detail = args[1:]
            write_result(path, int(uid), json.loads(requested_at), healed == "true", action, detail)
        else:
            raise ValueError(f"unknown command {args[0]}")
        return 0
    except Exception as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
