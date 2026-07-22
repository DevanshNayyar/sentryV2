"""Pure ``input -> repo directory`` — the only place untrusted bytes/URLs touch the disk.

Two entry points, both fail-closed (raise ``MaterializeError`` -> the transport maps it to a
4xx; a scan is never started on unsafe input):

  * ``extract_zip``  — a dropped ``.zip``, guarded against zip-slip (path traversal), zip-bombs
                       (declared AND real-written byte caps + member count), and symlink escapes.
  * ``clone_repo``   — a public git URL, guarded against SSRF (https + host allowlist, no
                       userinfo, no ssh/file/git schemes, no localhost/IP) via a SHALLOW clone.

Neither function decides anything about the code it lands — it only makes a trustworthy local
tree for ``driver.scan``. No network egress except the git clone to an allowlisted host.
"""
from __future__ import annotations

import io
import ipaddress
import os
import stat
import subprocess
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from service.config import Settings


class MaterializeError(Exception):
    """Unsafe or unusable input. Maps to a 4xx — the scan never starts."""


# ─────────────────────────────── zip ────────────────────────────────
_S_IFLNK = 0o120000  # symlink mode bits in a zip entry's external_attr high half


def _is_symlink_entry(info: zipfile.ZipInfo) -> bool:
    """A zip entry stored as a symlink (its target would be written as file content, but we
    refuse it outright rather than reason about where it points)."""
    return stat.S_ISLNK((info.external_attr >> 16) & 0xFFFF)


def _safe_member_dest(dest: Path, name: str) -> Path:
    """Resolve ``name`` under ``dest`` and prove it stays inside — the zip-slip guard.

    Rejects absolute paths, drive-absolute/UNC, and any ``..`` that would escape ``dest``.
    Returns the safe absolute target path, or raises ``MaterializeError``.
    """
    if not name or name in (".", ".."):
        raise MaterializeError(f"unsafe zip entry name: {name!r}")
    # An absolute member (POSIX '/...' or Windows 'C:\\...') can never live under dest.
    if os.path.isabs(name) or (len(name) >= 2 and name[1] == ":"):
        raise MaterializeError(f"absolute path in zip entry: {name!r}")
    target = (dest / name).resolve()
    base = dest.resolve()
    if target != base and base not in target.parents:
        raise MaterializeError(f"zip-slip path escape: {name!r}")
    return target


def extract_zip(data: bytes, dest: Path, settings: Settings) -> Path:
    """Safely extract ``data`` (raw zip bytes) into ``dest`` and return the repo root.

    Enforced, in order: valid zip -> member count cap -> declared-size cap -> per-member
    path safety + symlink refusal -> streamed extraction with a REAL byte budget (so a
    spoofed ``file_size`` cannot outrun the cap). GitHub-style single-top-dir archives
    unwrap to that inner directory.
    """
    dest.mkdir(parents=True, exist_ok=True)
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise MaterializeError(f"not a valid zip archive: {exc}") from exc

    with zf:
        members = zf.infolist()
        if len(members) > settings.max_zip_members:
            raise MaterializeError(
                f"zip has too many entries ({len(members)} > {settings.max_zip_members})")

        declared = sum(m.file_size for m in members)
        if declared > settings.max_extracted_bytes:
            raise MaterializeError(
                f"zip declares {declared} uncompressed bytes > cap {settings.max_extracted_bytes}")

        budget = settings.max_extracted_bytes
        for info in members:
            if _is_symlink_entry(info):
                raise MaterializeError(f"symlink in zip refused: {info.filename!r}")
            target = _safe_member_dest(dest, info.filename)
            if info.is_dir() or info.filename.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            # Stream-copy with a running byte budget: the guard is on bytes ACTUALLY written,
            # not the (spoofable) declared size, so a lying header cannot exhaust the disk.
            with zf.open(info) as src, open(target, "wb") as out:
                while True:
                    chunk = src.read(64 * 1024)
                    if not chunk:
                        break
                    budget -= len(chunk)
                    if budget < 0:
                        raise MaterializeError("zip-bomb: extracted size exceeded cap")
                    out.write(chunk)

    return _repo_root(dest)


def _repo_root(dest: Path) -> Path:
    """Unwrap a single-top-level-directory archive (the common ``repo-main/`` shape) so the
    scanner sees the project root, not a one-entry wrapper."""
    entries = [p for p in dest.iterdir() if not p.name.startswith("__MACOSX")]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return dest


# ─────────────────────────────── git ────────────────────────────────
def validate_git_url(url: str, settings: Settings) -> str:
    """Validate a public git URL and return it normalized, or raise ``MaterializeError``.

    Fail-closed SSRF guard: scheme must be https; no embedded credentials (userinfo); host
    must be in the allowlist; the host must not be a bare IP or a loopback/localhost name.
    ssh (``git@``), ``file://``, ``git://`` and plain host paths are all refused — only an
    unauthenticated https clone of an allowlisted public host is permitted.
    """
    if not isinstance(url, str) or not url.strip():
        raise MaterializeError("empty git url")
    url = url.strip()
    parts = urlsplit(url)

    if parts.scheme != "https":
        raise MaterializeError(f"git url must be https (got scheme {parts.scheme!r})")
    if parts.username or parts.password or "@" in parts.netloc:
        raise MaterializeError("credentials in git url are not allowed")

    host = (parts.hostname or "").lower()
    if not host:
        raise MaterializeError("git url has no host")
    if host in ("localhost",) or host.endswith(".localhost"):
        raise MaterializeError("localhost git url refused")
    try:  # a literal IP (v4/v6) is never an allowlisted public code host here
        ipaddress.ip_address(host)
        raise MaterializeError("ip-literal git host refused")
    except ValueError:
        pass  # not an IP — good, it's a hostname
    if host not in settings.allowed_git_hosts:
        raise MaterializeError(
            f"git host {host!r} not in allowlist {list(settings.allowed_git_hosts)}")
    if not parts.path or parts.path in ("/", ""):
        raise MaterializeError("git url has no repository path")
    return url


def clone_repo(url: str, dest: Path, settings: Settings) -> Path:
    """Shallow-clone a validated public URL into ``dest`` and return the clone root.

    ``--depth 1`` (no history), credentials disabled via env, and a hard timeout. A non-zero
    git exit or a timeout raises ``MaterializeError`` — the scan never starts on a failed clone.
    """
    url = validate_git_url(url, settings)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / "repo"
    # Belt-and-suspenders: refuse any interactive credential prompt or config-injected helper.
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="", GCM_INTERACTIVE="never")
    try:
        proc = subprocess.run(
            ["git", "clone", "--depth", "1", "--no-tags", "--single-branch", "--", url, str(target)],
            capture_output=True, text=True, timeout=settings.clone_timeout_s, env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise MaterializeError(f"git clone timed out after {settings.clone_timeout_s}s") from exc
    except OSError as exc:
        raise MaterializeError(f"git clone could not run: {exc}") from exc
    if proc.returncode != 0:
        # Surface git's stderr tail, not the full (possibly noisy) output.
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:] or ["unknown error"]
        raise MaterializeError(f"git clone failed: {tail[0]}")
    return target
