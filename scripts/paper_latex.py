"""Read paper/main.tex into plain-text search passages, one section at a time.

Reading the LaTeX keeps each passage inside its section, leaves out the author
block, affiliations, figures, and bibliography, and labels sections the way the
PDF does ("II-A. Machine Model", "IV-B. Operating Envelope").
A table becomes one passage of its own. scripts/build_search_index.py places
each passage on its PDF page and checks its words against the PDF text.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEX = ROOT / "paper" / "main.tex"
PASSAGE_WORDS = 90  # a passage ends at the first sentence end past this
MIN_TAIL_WORDS = 30  # a shorter last piece joins the passage before it
DROP = ("figure", "figure*", "tikzpicture", "IEEEkeywords")
ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
SYMBOLS = {
    r"\times": "×",
    r"\alpha": "α",
    r"\lambda": "λ",
    r"\theta": "θ",
    r"\omega": "ω",
    r"\Omega": "Ω",
    r"\Delta": "Δ",
    r"\mu": "µ",
    r"\circ": "°",
    r"\in": "∈",
    r"\pm": "±",
    r"\le": "≤",
    r"\ge": "≥",
    r"\min": "min",
    r"\max": "max",
    r"\sum": "Σ",
    r"\qquad": " ",
    r"\quad": " ",
}
SUPERSCRIPTS = {"2": "²", "3": "³", "-1": "⁻¹"}
ACCENTS = {r"\i{}": "ı", r"\c{s}": "ş", r"\c{c}": "ç", r"\"o": "ö", r"\"u": "ü"}


def body(src: str) -> str:
    """The text from the abstract to the bibliography, without comments."""
    src = re.sub(r"(?<!\\)%.*", "", src)
    return src[src.index(r"\begin{abstract}") : src.index(r"\bibliographystyle")]


def numbering(src: str) -> dict[str, str]:
    """What each \\ref prints: figures and equations 1, 2, ...; tables and sections I, II, ..."""
    labels: dict[str, str] = {}
    counts = {"fig": 0, "tab": 0, "eq": 0, "sec": 0}
    last = "sec"
    pattern = r"\\begin\{(figure\*?|table|equation)\}|\\section\{|\\label\{([^}]+)\}"
    for m in re.finditer(pattern, src):
        env = m.group(1)
        if env:
            last = {"figure": "fig", "figure*": "fig", "table": "tab", "equation": "eq"}[env]
            counts[last] += 1
        elif m.group(0).startswith(r"\section"):
            last = "sec"
            counts[last] += 1
        else:
            n = counts[last]
            labels[m.group(2)] = ROMAN[n] if last in ("tab", "sec") else str(n)
    return labels


def citation_numbers(src: str) -> dict[str, int]:
    """IEEEtran numbers references in the order they are first cited."""
    order: dict[str, int] = {}
    for keys in re.findall(r"\\cite\{([^}]+)\}", src):
        for key in keys.split(","):
            order.setdefault(key.strip(), len(order) + 1)
    return order


def format_citations(nums: list[int]) -> str:
    """Format sorted IEEE citation numbers with cite-package ranges (e.g., [1]–[3])."""
    ordered = sorted(set(nums))
    parts: list[str] = []
    i = 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and ordered[j + 1] == ordered[j] + 1:
            j += 1
        if j - i >= 2:
            parts.append(f"[{ordered[i]}]–[{ordered[j]}]")
        else:
            parts.extend(f"[{n}]" for n in ordered[i : j + 1])
        i = j + 1
    return ", ".join(parts)


def _strip_braced_arg(s: str, start: int) -> tuple[str, int]:
    """Return (content, end_index) for a balanced {...} group starting at start."""
    if start >= len(s) or s[start] != "{":
        raise ValueError(f"expected '{{' at position {start} in {s!r}")
    depth = 0
    for idx in range(start, len(s)):
        if s[idx] == "{":
            depth += 1
        elif s[idx] == "}":
            depth -= 1
            if depth == 0:
                return s[start + 1 : idx], idx + 1
    raise ValueError(f"unclosed '{{' in {s!r}")


def _expand_math_macros(s: str) -> str:
    """Convert nested \\frac{a}{b} and \\sqrt{a} into linear plain-text math."""
    for cmd in (r"\frac", r"\sqrt"):
        while cmd in s:
            pos = s.index(cmd)
            a, nxt = _strip_braced_arg(s, pos + len(cmd))
            if cmd == r"\frac":
                b, end = _strip_braced_arg(s, nxt)
                rep = f"({a})/({b})" if any(c in a + b for c in "+- ") else f"{a}/{b}"
            else:
                end = nxt
                rep = f"√({a})"
            s = s[:pos] + rep + s[end:]
    return s


def _render_math(s: str) -> str:
    s = _expand_math_macros(s)
    s = re.sub(r"\\sum_\{([^}]*)\}", r"Σ(\1) ", s)
    for k, v in SYMBOLS.items():
        s = s.replace(k, v)
    s = re.sub(r"\\math(?:cal|bf|rm)\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\^\{(-?\d+)\}", lambda m: SUPERSCRIPTS.get(m[1], m[1]), s)
    s = re.sub(r"\^(\d)", lambda m: SUPERSCRIPTS.get(m[1], m[1]), s)
    s = s.replace("{", "").replace("}", "").replace("_", "").replace("^", "")
    # Space between coefficient and derivative (e.g., Jdω/dt -> J dω/dt).
    s = re.sub(r"(\)|J)(d[a-zθω])", r"\1 \2", s)
    return " ".join(s.split())


def inline(
    text: str, labels: dict[str, str], cites: dict[str, int], *, drop_eq: bool = False
) -> str:
    """LaTeX markup to the words the PDF shows. Unknown commands stop the build."""
    for k, v in ACCENTS.items():
        text = text.replace(k, v)
    text = re.sub(
        r"\\cite\{([^}]+)\}",
        lambda m: format_citations([cites[k.strip()] for k in m[1].split(",")]),
        text,
    )
    text = re.sub(r"\\eqref\{([^}]+)\}", lambda m: f"({labels[m[1]]})", text)
    text = re.sub(r"\\ref\{([^}]+)\}", lambda m: labels[m[1]], text)
    text = re.sub(r"\\label\{[^}]*\}", "", text)
    text = re.sub(
        r"\\begin\{equation\}(.*?)\\end\{equation\}",
        (lambda _m: " ") if drop_eq else (lambda m: " " + _render_math(m[1]) + " "),
        text,
        flags=re.DOTALL,
    )
    text = re.sub(r"\$([^$]+)\$", lambda m: _render_math(m[1]), text)
    text = re.sub(r"\\(?:textbf|emph|textit|texttt|path)\{([^}]*)\}", r"\1", text)
    text = text.replace(r"\%", "%").replace(r"\,", " ").replace("~", " ").replace("--", "–")
    if re.search(r"\\[A-Za-z]", text):
        raise ValueError(f"unhandled LaTeX command in: {text[:120]}")
    return " ".join(text.split())


def table_text(env: str, labels: dict[str, str], cites: dict[str, int]) -> tuple[str, list[str]]:
    """A table as one sentence per row, plus its cells for the PDF check."""
    cap_match = re.search(r"\\caption\{([^}]*)\}", env)
    lbl_match = re.search(r"\\label\{([^}]+)\}", env)
    if cap_match is None or lbl_match is None:
        raise ValueError("table missing caption or label")
    caption = inline(cap_match[1], labels, cites)
    number = labels[lbl_match[1]]
    top = env.index(r"\toprule") + len(r"\toprule")
    mid = env.index(r"\midrule")
    bottom = env.index(r"\bottomrule")
    head = [inline(c, labels, cites) for c in env[top:mid].split(r"\\")[0].split("&")]
    rows: list[str] = []
    cells = [*head]
    for raw in env[mid + len(r"\midrule") : bottom].split(r"\\"):
        line = raw.replace(r"\midrule", "")
        if r"\multicolumn" in line:  # a group label row, not data
            continue
        row = [inline(c, labels, cites) for c in line.split("&")]
        if len(row) < 2:
            continue
        cells += row
        if len(head) == 2 and head[1].lower() == "value":
            rows.append(f"{row[0]}: {row[1]}.")
        else:
            parts = ", ".join(f"{v} {h.lower()}" for h, v in zip(head[1:], row[1:], strict=True))
            rows.append(f"{row[0]}: {parts}.")
    return f"Table {number}, {caption.lower()}. " + " ".join(rows), cells


def blocks(src: str):
    """Yield (section label, kind, text, check_text, table cells) in reading order."""
    labels, cites = numbering(src), citation_numbers(src)
    text = body(src)
    for env in DROP:
        text = re.sub(
            rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}",
            "\n\n",
            text,
            flags=re.DOTALL,
        )
    section, sec_n, sub_n, pos = "Abstract", 0, 0, 0
    token = re.compile(
        r"\\section\*?\{([^}]*)\}|\\subsection\{([^}]*)\}|\\begin\{table\}.*?\\end\{table\}",
        re.DOTALL,
    )
    for m in [*token.finditer(text), None]:
        chunk = text[pos : m.start() if m else len(text)]
        for raw in re.split(r"\n\s*\n", chunk):
            para = re.sub(r"\\(begin|end)\{(abstract|enumerate|itemize)\}", "", raw)
            for item in re.split(r"\\item\s*", para):
                words = inline(item, labels, cites)
                if words:
                    # Prose pieces around display equations, checked individually against PDF text
                    # since 2D fractions do not linearize in the same order in pdftotext.
                    prose_parts = [
                        inline(part, labels, cites)
                        for part in re.split(
                            r"\\begin\{equation\}.*?\\end\{equation\}", item, flags=re.DOTALL
                        )
                    ]
                    yield section, "text", words, [p for p in prose_parts if p], None
        if m is None:
            return
        pos = m.end()
        if m[1] is not None:
            if m[0].startswith(r"\section*"):
                section = m[1]
            else:
                sec_n, sub_n = sec_n + 1, 0
                section = f"{ROMAN[sec_n]}. {m[1]}"
        elif m[2] is not None:
            sub_n += 1
            section = f"{ROMAN[sec_n]}-{chr(64 + sub_n)}. {m[2]}"
        else:
            words, cells = table_text(m[0], labels, cites)
            yield section, "table", words, [], cells


def passages(src: str | None = None) -> list[dict]:
    """Passages of about PASSAGE_WORDS words, cut at sentence ends, never across sections."""
    src = src if src is not None else TEX.read_text(encoding="utf-8")
    out: list[dict] = []
    current: list[str] = []
    current_prose: list[str] = []
    current_section: str | None = None

    def flush() -> None:
        nonlocal current, current_prose
        if not current:
            return
        last = out[-1] if out else None
        if (
            last
            and len(current) < MIN_TAIL_WORDS
            and last["section"] == current_section
            and "cells" not in last
        ):
            last["text"] += " " + " ".join(current)
            last["prose"].extend(current_prose)
        else:
            out.append(
                {
                    "section": current_section,
                    "text": " ".join(current),
                    "prose": list(current_prose),
                }
            )
        current = []
        current_prose = []

    for section, kind, text, prose_parts, cells in blocks(src):
        if section != current_section:
            flush()
            current_section = section
        if kind == "table":
            flush()
            out.append({"section": section, "text": text, "cells": cells})
            continue
        current_prose.extend(prose_parts)
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z(\[])", text):
            current += sentence.split()
            if len(current) >= PASSAGE_WORDS:
                flush()
    flush()
    return out


if __name__ == "__main__":
    for p in passages():
        print(f"[{p['section']}] {len(p['text'].split())}w {p['text'][:100]}")
