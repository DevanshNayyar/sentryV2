"""Both-polarity safety gates for the materialize layer: every guard must FIRE on the malicious
input AND stay SILENT (succeed) on the benign one. One side alone proves nothing."""
from __future__ import annotations

import io
import zipfile

import pytest

from service.config import Settings
from service.materialize import (
    MaterializeError,
    clone_repo,
    extract_zip,
    validate_git_url,
)


def _zip(entries: dict[str, bytes], *, infos: dict[str, zipfile.ZipInfo] | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr((infos or {}).get(name, name), data)
    return buf.getvalue()


# ─────────────────────────── zip-slip (path traversal) ───────────────────────────
def test_zip_slip_relative_escape_is_rejected(tmp_path):
    data = _zip({"../../evil.txt": b"pwned"})
    with pytest.raises(MaterializeError, match="zip-slip"):
        extract_zip(data, tmp_path / "out", Settings())


def test_zip_absolute_path_is_rejected(tmp_path):
    data = _zip({"/etc/evil": b"pwned"})
    with pytest.raises(MaterializeError, match="absolute path"):
        extract_zip(data, tmp_path / "out", Settings())


def test_benign_zip_extracts_and_unwraps_single_top_dir(tmp_path):
    data = _zip({"repo-main/a.py": b"print(1)\n", "repo-main/pkg/b.py": b"x=2\n"})
    root = extract_zip(data, tmp_path / "out", Settings())
    assert root.name == "repo-main"               # single-top-dir unwrap (the GitHub-zip shape)
    assert (root / "a.py").read_bytes() == b"print(1)\n"
    assert (root / "pkg" / "b.py").exists()


# ─────────────────────────── zip-bomb + symlink ───────────────────────────
def test_zip_symlink_entry_is_rejected(tmp_path):
    info = zipfile.ZipInfo("link")
    info.external_attr = (0o120777 & 0xFFFF) << 16          # S_IFLNK mode
    data = _zip({"link": b"/etc/passwd"}, infos={"link": info})
    with pytest.raises(MaterializeError, match="symlink"):
        extract_zip(data, tmp_path / "out", Settings())


def test_zip_member_count_cap_fires(tmp_path):
    data = _zip({f"f{i}.txt": b"x" for i in range(4)})
    with pytest.raises(MaterializeError, match="too many entries"):
        extract_zip(data, tmp_path / "out", Settings(max_zip_members=2))


def test_zip_declared_size_cap_fires(tmp_path):
    data = _zip({"big.txt": b"A" * 500})
    with pytest.raises(MaterializeError, match="uncompressed bytes"):
        extract_zip(data, tmp_path / "out", Settings(max_extracted_bytes=100))


def test_benign_small_zip_within_caps_succeeds(tmp_path):
    data = _zip({"repo/a.txt": b"A" * 50})
    root = extract_zip(data, tmp_path / "out", Settings(max_extracted_bytes=1000, max_zip_members=10))
    assert (root / "a.txt").read_bytes() == b"A" * 50


# ─────────────────────────── git URL validation (SSRF) ───────────────────────────
@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/owner/repo",          # not https
        "git://github.com/owner/repo",           # git scheme
        "file:///etc/passwd",                    # file scheme
        "git@github.com:owner/repo.git",         # ssh (no scheme)
        "https://user:pw@github.com/owner/repo", # embedded credentials
        "https://github.com@evil.com/owner/repo",# host is actually evil.com
        "https://localhost/owner/repo",          # loopback name
        "https://127.0.0.1/owner/repo",          # ip literal
        "https://gitlab.com/owner/repo",         # not in allowlist
        "https://github.com",                    # no repo path
        "https://github.com/",                   # empty repo path
    ],
)
def test_unsafe_git_urls_are_rejected(url):
    with pytest.raises(MaterializeError):
        validate_git_url(url, Settings())


def test_public_github_https_url_is_accepted():
    ok = "https://github.com/owner/repo"
    assert validate_git_url(ok, Settings()) == ok
    # a .git suffix and deeper path are equally fine
    assert validate_git_url("https://github.com/owner/repo.git", Settings()).endswith(".git")


def test_extra_allowlisted_host_is_accepted():
    s = Settings(allowed_git_hosts=("github.com", "git.example.org"))
    assert validate_git_url("https://git.example.org/o/r", s).startswith("https://git.example.org")


def test_clone_refuses_unsafe_url_before_running_git(tmp_path):
    # An unsafe URL must be refused at validation — git is never invoked.
    with pytest.raises(MaterializeError):
        clone_repo("file:///etc/passwd", tmp_path, Settings())
