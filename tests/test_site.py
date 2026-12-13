"""Static checks for the GitHub Pages site under site/."""

from __future__ import annotations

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
