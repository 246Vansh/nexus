"""Write a git-ignored .env with fresh random passwords. Never prints secrets."""
import os
import secrets
import subprocess
import sys
from pathlib import Path

KEYS = [
    "POSTGRES_PASSWORD",
    "NEXUS_APP_PASSWORD",
    "NEXUS_OUTBOX_RELAY_PASSWORD",
    "NEXUS_MAILER_PASSWORD",
    "NEXUS_MIGRATOR_PASSWORD",
]
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def harden_windows_acl(path: Path) -> None:
    """Restrict THIS file only: drop inherited ACEs, grant current user, SYSTEM, Administrators."""
    user = os.environ["USERNAME"]
    subprocess.run(
        ["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:(F)",
         "*S-1-5-18:(F)", "*S-1-5-32-544:(F)"],
        capture_output=True, check=True,
    )


def check_windows_acl(path: Path) -> None:
    """Verify (never loosen) that only the current user, SYSTEM and Administrators have access."""
    out = subprocess.run(["icacls", str(path)], capture_output=True, text=True, check=True).stdout
    user = os.environ.get("USERNAME", "").lower()
    allowed = ("nt authority\\system", "builtin\\administrators", "\\" + user)
    bad = []
    for line in out.splitlines():
        line = line.replace(str(path), "").strip()
        if not line or line.startswith("Successfully"):
            continue
        if not any(a in line.lower() for a in allowed):
            bad.append(line.split(":")[0])
    if bad:
        print(f"WARNING: {path.name} ACL grants access to: {bad}", file=sys.stderr)
        sys.exit(2)


def main(argv: list[str]) -> int:
    force = "--force" in argv
    if ENV_PATH.exists() and not force:
        print(f"{ENV_PATH.name} exists; use --force to overwrite", file=sys.stderr)
        return 1
    text = "".join(f"{k}={secrets.token_urlsafe(32)}\n" for k in KEYS)
    fd = os.open(ENV_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        if os.name == "nt":  # restrict the still-empty file before any secret is written
            harden_windows_acl(ENV_PATH)
        f.write(text)
    if os.name == "nt":
        check_windows_acl(ENV_PATH)
    print(f"wrote {ENV_PATH.name} with keys: {', '.join(KEYS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
