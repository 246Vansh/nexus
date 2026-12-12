"""Write a git-ignored .env with fresh random passwords. Never prints secrets.

The secrets are written only into a temp file whose ACL has been hardened and verified,
which is then moved onto .env with os.replace (an existing .env is untouched on failure).
"""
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


def allowed_principals(env=os.environ) -> set[str]:
    """Exact (lower-cased) principals allowed on the secrets file."""
    user = env.get("USERNAME", "")
    domains = {d for d in (env.get("COMPUTERNAME"), env.get("USERDOMAIN")) if d}
    bs = chr(92)
    allowed = {f"nt authority{bs}system", f"builtin{bs}administrators"}
    allowed |= {f"{d}{bs}{user}".lower() for d in domains}
    return allowed


def acl_violations(icacls_output: str, path: str, allowed: set[str]) -> list[str]:
    """Principals in `icacls <path>` output that are not exactly in `allowed`."""
    bad = []
    for line in icacls_output.splitlines():
        line = line.strip()
        if line.startswith(path):
            line = line[len(path):].strip()
        if not line or line.startswith("Successfully") or ":(" not in line:
            continue
        principal = line.split(":(", 1)[0].strip()
        if principal.lower() not in allowed:
            bad.append(principal)
    return bad


def harden_windows_acl(path: Path) -> None:
    """Restrict THIS file only: drop inherited ACEs, grant current user, SYSTEM, Administrators."""
    user = os.environ["USERNAME"]
    subprocess.run(
        ["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:(F)",
         "*S-1-5-18:(F)", "*S-1-5-32-544:(F)"],
        capture_output=True, check=True,
    )


def check_windows_acl(path: Path) -> list[str]:
    out = subprocess.run(["icacls", str(path)], capture_output=True, text=True, check=True).stdout
    return acl_violations(out, str(path), allowed_principals())


def write_secure(target: Path, text: str, harden=harden_windows_acl, verify=check_windows_acl) -> int:
    """Create temp (O_EXCL, 0600), harden+verify its ACL, then write secrets and replace target."""
    tmp = target.with_name(f"{target.name}.tmp-{secrets.token_hex(4)}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    try:
        if os.name != "nt":
            os.fchmod(fd, 0o600)
        os.close(fd)  # empty file so far: no secret has been written
        if os.name == "nt":
            harden(tmp)
            bad = verify(tmp)
            if bad:
                print(f"{target.name} not written: temp ACL grants access to {bad}", file=sys.stderr)
                tmp.unlink(missing_ok=True)
                return 2
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return 0


def main(argv: list[str]) -> int:
    force = "--force" in argv
    if ENV_PATH.exists() and not force:
        print(f"{ENV_PATH.name} exists; use --force to overwrite", file=sys.stderr)
        return 1
    text = "".join(f"{k}={secrets.token_urlsafe(32)}\n" for k in KEYS)
    rc = write_secure(ENV_PATH, text)
    if rc == 0:
        print(f"wrote {ENV_PATH.name} with keys: {', '.join(KEYS)}")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
