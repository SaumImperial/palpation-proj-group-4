"""Create or update a login user in data/users.json (gitignored).

Run from the repo root::

    python scripts/add_user.py carla            # prompts for a password
    python scripts/add_user.py carla --delete

Passwords are stored as salted PBKDF2-SHA256 hashes. Once the file exists the
API requires login (see backend/app/api/auth.py).
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import config  # noqa: E402
from app.api.auth import hash_password  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("username")
    ap.add_argument("--delete", action="store_true")
    ap.add_argument("--password", help="non-interactive (avoid in shared shells)")
    args = ap.parse_args()
    path = config.users_json()
    users = json.loads(path.read_text()) if path.is_file() else {}
    if args.delete:
        users.pop(args.username, None)
    else:
        pw = args.password or getpass.getpass(f"password for {args.username}: ")
        if len(pw) < 4:
            sys.exit("use at least 4 characters")
        salt, digest = hash_password(pw)
        users[args.username] = {"salt": salt, "hash": digest}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(users, indent=2))
    try:
        path.chmod(0o600)
    except OSError:
        pass
    print(f"{'removed' if args.delete else 'saved'} {args.username}; {len(users)} user(s) in {path}")


if __name__ == "__main__":
    main()
