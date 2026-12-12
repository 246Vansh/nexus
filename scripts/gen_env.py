"""Write a git-ignored .env with fresh random passwords. Never prints secrets."""
import secrets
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


def main(argv: list[str]) -> int:
    force = "--force" in argv
    if ENV_PATH.exists() and not force:
        print(f"{ENV_PATH.name} exists; use --force to overwrite", file=sys.stderr)
        return 1
    text = "".join(f"{k}={secrets.token_urlsafe(32)}\n" for k in KEYS)
    with open(ENV_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"wrote {ENV_PATH.name} with keys: {', '.join(KEYS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
