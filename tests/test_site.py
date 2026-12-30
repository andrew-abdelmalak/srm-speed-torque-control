"""Static checks for the GitHub Pages site under site/."""

from __future__ import annotations

import base64
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

REPO_ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = REPO_ROOT / "site"
INDEX_HTML = SITE_DIR / "index.html"

ALLOWED_EXTERNAL_PREFIXES = (
    "https://github.com/andrew-abdelmalak/srm-speed-torque-control",
    "https://github.com/andrew-abdelmalak",
)

COURSE_LABEL_RE = re.compile(
    r"\b(?:Milestone|MS\d+|MCTR|ELCT|CSEN|Group\s+\d+|Team\s+\d+)\b",
    re.IGNORECASE,
)


class _RefCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.refs: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, val in attrs:
            if name in ("href", "src") and val:
                self.refs.append((name, val))


def _collect_refs(html: str) -> list[tuple[str, str]]:
    parser = _RefCollector()
    parser.feed(html)
    return parser.refs


def test_local_assets_exist() -> None:
    """Every local href/src in site/index.html resolves to a tracked file."""
    html = INDEX_HTML.read_text(encoding="utf-8")
    for attr, ref in _collect_refs(html):
        if ref.startswith(("#", "http://", "https://", "mailto:", "data:")):
            continue
        parsed = urlsplit(ref)
        if parsed.path == "pdfjs/web/viewer.html":
            file_vals = parse_qs(parsed.query).get("file", [])
            assert file_vals, f"PDF.js link missing file query param: {ref}"
            rel_pdf = file_vals[0].removeprefix("../../")
            target = REPO_ROOT / rel_pdf
            assert target.is_file(), f"PDF.js target missing: {target} (from {attr}={ref})"
            continue
        target = SITE_DIR / parsed.path
        assert target.is_file(), f"Local {attr} target missing: {target} (from {ref})"


def test_no_unapproved_external_links() -> None:
    """No external http(s) src/href except GitHub links to this repo or author profile."""
    html = INDEX_HTML.read_text(encoding="utf-8")
    for attr, ref in _collect_refs(html):
        if not ref.startswith(("http://", "https://")):
            continue
        assert attr == "href", f"External {attr} not allowed: {ref}"
        allowed = any(
            ref == prefix or ref.startswith(prefix + "/") for prefix in ALLOWED_EXTERNAL_PREFIXES
        )
        assert allowed, f"Unexpected external URL: {ref}"
        assert not ref.endswith(".pdf"), f"PDF should use local PDF.js viewer, not GitHub: {ref}"


def test_no_em_dash_or_course_labels() -> None:
    """site/index.html contains no em dashes and no course/milestone labels."""
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert "\u2014" not in html, "Em dash found in site/index.html"
    matches = COURSE_LABEL_RE.findall(html)
    assert not matches, f"Course/milestone labels found in site/index.html: {matches}"


def test_ask_section_and_assets() -> None:
    """Ask section, self-hosted ask.js, pinned vendor manifest, and search index are wired."""
    html = INDEX_HTML.read_text(encoding="utf-8")
    for needle in (
        'href="#ask"',
        'id="ask-form"',
        'id="ask-input"',
        'id="ask-status"',
        'id="ask-results"',
        'src="ask.js"',
    ):
        assert needle in html, f"Missing {needle} in site/index.html"

    ask_js = (SITE_DIR / "ask.js").read_text(encoding="utf-8")
    assert "\u2014" not in ask_js, "Em dash found in site/ask.js"
    assert "http://" not in ask_js and "https://" not in ask_js, "External CDN URL in site/ask.js"
    assert "./vendor/transformers/transformers.min.js" in ask_js
    assert "pdfjs/web/viewer.html?file=../../docs/" in ask_js

    vendor = json.loads((REPO_ROOT / "scripts" / "vendor.json").read_text(encoding="utf-8"))
    assert vendor["files"], "scripts/vendor.json must list pinned files"
    for entry in vendor["files"]:
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]), f"Bad sha256 for {entry['path']}"

    index = json.loads((SITE_DIR / "search-index.json").read_text(encoding="utf-8"))
    assert index["dim"] == 384
    assert index["dtype"] == "q8"
    assert len(index["passages"]) > 0
    raw = base64.b64decode(index["vectors"])
    assert len(raw) == len(index["passages"]) * index["dim"]


def test_fetch_vendor_verifies_and_rejects_stale_digest(tmp_path: Path, monkeypatch) -> None:
    """fetch_vendor writes matching bytes and rejects a stale or mismatched SHA-256."""
    import hashlib
    import io
    import sys
    import tarfile

    import pytest

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import fetch_vendor

    payload = b"export const ok = true;\n"
    expected_sha = hashlib.sha256(payload).hexdigest()

    def fake_package(_name: str, _version: str) -> tuple[tarfile.TarFile, dict]:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            info = tarfile.TarInfo("package/dist/demo.js")
            info.size = len(payload)
            tar.addfile(info, io.BytesIO(payload))
        buf.seek(0)
        return tarfile.open(fileobj=buf, mode="r"), {}

    monkeypatch.setattr(fetch_vendor, "package", fake_package)

    good_manifest = tmp_path / "vendor-good.json"
    good_manifest.write_text(
        json.dumps(
            {
                "files": [
                    {
                        "package": "demo",
                        "version": "1.0.0",
                        "file": "dist/demo.js",
                        "path": "demo/demo.js",
                        "sha256": expected_sha,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(fetch_vendor, "MANIFEST", good_manifest)
    good_out = tmp_path / "good"
    fetch_vendor.fetch(good_out)
    assert (good_out / "demo" / "demo.js").read_bytes() == payload

    stale_manifest = tmp_path / "vendor-stale.json"
    stale_manifest.write_text(
        json.dumps(
            {
                "files": [
                    {
                        "package": "demo",
                        "version": "1.0.0",
                        "file": "dist/demo.js",
                        "path": "demo/demo.js",
                        "sha256": "0" * 64,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(fetch_vendor, "MANIFEST", stale_manifest)
    stale_out = tmp_path / "stale"
    with pytest.raises(SystemExit, match=r"sha256 does not match vendor\.json"):
        fetch_vendor.fetch(stale_out)
    assert not (stale_out / "demo" / "demo.js").exists()
