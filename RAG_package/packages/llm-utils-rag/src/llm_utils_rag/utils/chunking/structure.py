"""Structure helpers shared by chunkers.

Provides:
- **Segment locators**: detect page / slide / sheet markers emitted by extractors
  (``--- Page N ---``, ``<!-- Page N -->``, ``--- Slide N ---``, ``### Sheet: name``)
  and map any character range back to ``page_start/page_end``, ``slide_start/slide_end``,
  ``sheet_name`` so every chunk can be cited precisely.
- **Line ranges** for source code chunks.
- **Code symbol index**: lightweight, regex + indentation based enclosing-symbol
  detection (``Class > method``) used for code breadcrumbs.
- **Token length functions**: size chunks in tokens of the embedding model instead of
  characters (Vietnamese text uses ~2x more tokens per character than English).
"""

from __future__ import annotations

import bisect
import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

# ── Segment markers ────────────────────────────────────────────────────

_SEGMENT_MARKER_RE = re.compile(
    r"^[ \t]*(?:"
    r"---[ \t]*(?P<pkind>Page|Slide)[ \t]+(?P<pnum>\d+)[ \t]*---"
    r"|<!--[ \t]*Page[ \t]+(?P<vnum>\d+)[ \t]*-->"
    r"|#{2,3}[ \t]+Sheet:[ \t]*(?P<sheet>[^\n]+?)(?:[ \t]+\(\d+[ \t]+rows?,[ \t]*\d+[ \t]+columns?\))?"
    r")[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)

# Page markers are pure layout noise once positions are known → stripped from chunk text.
# Slide / Sheet markers carry meaning ("Slide 3", "Sheet: Revenue") → kept.
_PAGE_MARKER_LINE_RE = re.compile(
    r"^[ \t]*(?:---[ \t]*Page[ \t]+\d+[ \t]*---|<!--[ \t]*Page[ \t]+\d+[ \t]*-->)[ \t]*\n?",
    re.MULTILINE | re.IGNORECASE,
)


@dataclass(frozen=True)
class SegmentSpan:
    """A located structural segment: [start, end) character range of one page/slide/sheet."""

    start: int
    end: int
    kind: str  # "page" | "slide" | "sheet"
    value: Union[int, str]


def find_segment_spans(text: str) -> List[SegmentSpan]:
    """Detect page/slide/sheet segments in extracted text.

    Each segment runs from its marker to the next marker of the same kind (or end of text).
    """
    if not text:
        return []
    raw: Dict[str, List[Tuple[int, Union[int, str]]]] = {}
    for m in _SEGMENT_MARKER_RE.finditer(text):
        if m.group("pkind"):
            kind = m.group("pkind").lower()
            value: Union[int, str] = int(m.group("pnum"))
        elif m.group("vnum"):
            kind, value = "page", int(m.group("vnum"))
        else:
            kind, value = "sheet", m.group("sheet").strip()
        raw.setdefault(kind, []).append((m.start(), value))

    spans: List[SegmentSpan] = []
    for kind, items in raw.items():
        for i, (start, value) in enumerate(items):
            end = items[i + 1][0] if i + 1 < len(items) else len(text)
            spans.append(SegmentSpan(start=start, end=end, kind=kind, value=value))
    spans.sort(key=lambda s: (s.start, s.kind))
    return spans


def locate_range(spans: List[SegmentSpan], start: int, end: int) -> Dict[str, Any]:
    """Return locator metadata for the character range [start, end)."""
    if not spans or end <= start:
        return {}
    hits: Dict[str, List[Union[int, str]]] = {}
    for s in spans:
        if s.start >= end:
            break
        if s.end > start:
            hits.setdefault(s.kind, []).append(s.value)

    loc: Dict[str, Any] = {}
    if hits.get("page"):
        pages = [int(v) for v in hits["page"]]
        loc["page_start"], loc["page_end"] = min(pages), max(pages)
    if hits.get("slide"):
        slides = [int(v) for v in hits["slide"]]
        loc["slide_start"], loc["slide_end"] = min(slides), max(slides)
    if hits.get("sheet"):
        sheets = [str(v) for v in hits["sheet"]]
        loc["sheet_name"] = sheets[0]
        if len(sheets) > 1:
            loc["sheet_names"] = sheets
    return loc


def strip_page_markers(text: str) -> str:
    """Remove page marker lines (layout noise) while keeping all other content."""
    if not text:
        return text
    return _PAGE_MARKER_LINE_RE.sub("", text).strip("\n")


def line_range(text: str, start: int, end: int) -> Tuple[int, int]:
    """1-based inclusive (line_start, line_end) for character range [start, end)."""
    start = max(0, min(start, len(text)))
    end = max(start, min(end, len(text)))
    line_start = text.count("\n", 0, start) + 1
    content = text[start:end].rstrip("\n")
    line_end = line_start + content.count("\n")
    return line_start, line_end


def format_locator(meta: Dict[str, Any]) -> str:
    """Human-readable, quote-free locator (e.g. ``p.3-4``, ``slide 5``, ``sheet:Revenue``, ``L10-42``)."""
    if not meta:
        return ""
    parts: List[str] = []

    def _rng(prefix: str, a: Any, b: Any) -> Optional[str]:
        if a is None:
            return None
        return f"{prefix}{a}" if b in (None, a) else f"{prefix}{a}-{b}"

    for key_a, key_b, prefix in (
        ("page_start", "page_end", "p."),
        ("slide_start", "slide_end", "slide "),
        ("line_start", "line_end", "L"),
    ):
        s = _rng(prefix, meta.get(key_a), meta.get(key_b))
        if s:
            parts.append(s)
    if meta.get("sheet_name"):
        parts.insert(0, f"sheet:{meta['sheet_name']}")
    return ", ".join(parts)


LOCATOR_KEYS = (
    "page_start",
    "page_end",
    "slide_start",
    "slide_end",
    "sheet_name",
    "sheet_names",
    "line_start",
    "line_end",
)


# ── Code symbol index ──────────────────────────────────────────────────

_MODIFIERS = (
    r"(?:(?:export|default|public|private|protected|internal|static|abstract|final|override|"
    r"virtual|async|sealed|open|inline|extern|unsafe|pub(?:\([^)]*\))?|data|case)\s+)*"
)
_DEF_RE = re.compile(
    r"^(?P<indent>[ \t]*)" + _MODIFIERS + r"(?:"
    r"(?:class|interface|struct|enum|trait|impl|object|module|namespace|record|protocol|extension)"
    r"\s+(?P<cls>[A-Za-z_][\w]*)"
    r"|(?:def|fn|func|function|fun|sub|proc|defp?|defmodule)\s+(?:\([^)]*\)\s*)?(?P<fn>[A-Za-z_$][\w$?!]*)"
    r"|(?:const|let|var)\s+(?P<arrow>[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s*)?"
    r"(?:function\b|\([^)]*\)\s*(?::[^=]+)?=>|[A-Za-z_$][\w$]*\s*=>)"
    r")",
)
# C-family methods without a keyword: `public int compute(int x) {`
_CFAMILY_METHOD_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?:(?:public|private|protected|static|final|virtual|override|async|inline|"
    r"const|synchronized|abstract|extern)\s+)*[\w<>\[\],.:*&?]+\s+[*&]?(?P<meth>[A-Za-z_]\w*)\s*\([^;]*$"
)
_CFAMILY_LANGS = {"java", "c", "cpp", "csharp", "kotlin", "scala", "swift", "php", "go", "rust"}
_NOT_METHOD_NAMES = {
    "if", "for", "while", "switch", "return", "catch", "new", "else", "sizeof", "throw", "case",
    "do", "try", "using", "lock", "foreach", "synchronized", "await", "yield", "delete",
}
_INDENT_LANGS = {"python", "py", "nim", "elm", "haskell", "fsharp", "yaml"}
_PASSIVE_PREFIXES = (")", "]", "}", "@", "#", "//", "/*", "*", "else", "elif", "except", "finally", "catch")


def _indent_width(prefix: str) -> int:
    return len(prefix.replace("\t", "    "))


class CodeSymbolIndex:
    """Maps character offsets in a source file to the enclosing symbol path.

    Heuristic but language-agnostic: definitions are detected with regexes; scope ends
    on dedent (indentation languages) or on a closing brace at the definition indent.
    """

    def __init__(self, text: str, language: Optional[str] = None):
        self.language = (language or "").lower()
        self._offsets: List[int] = []
        self._paths: List[str] = []
        self._defs: List[Tuple[int, str]] = []  # (offset, qualified name)
        self._build(text or "")

    def _match_def(self, line: str) -> Optional[Tuple[int, str]]:
        m = _DEF_RE.match(line)
        if m:
            name = m.group("cls") or m.group("fn") or m.group("arrow")
            if name:
                return _indent_width(m.group("indent")), name
        if self.language in _CFAMILY_LANGS:
            m = _CFAMILY_METHOD_RE.match(line)
            if m and m.group("meth") not in _NOT_METHOD_NAMES:
                return _indent_width(m.group("indent")), m.group("meth")
        return None

    def _record(self, offset: int, stack: List[Tuple[int, str]]) -> None:
        path = " > ".join(name for _, name in stack)
        if self._paths and self._paths[-1] == path:
            return
        self._offsets.append(offset)
        self._paths.append(path)

    def _build(self, text: str) -> None:
        indent_based = self.language in _INDENT_LANGS
        stack: List[Tuple[int, str]] = []
        offset = 0
        self._record(0, stack)
        for line in text.splitlines(keepends=True):
            stripped = line.strip()
            if stripped:
                indent = _indent_width(line[: len(line) - len(line.lstrip())])
                found = self._match_def(line)
                if found:
                    d_indent, name = found
                    while stack and stack[-1][0] >= d_indent:
                        stack.pop()
                    stack.append((d_indent, name))
                    self._record(offset, stack)
                    self._defs.append((offset, " > ".join(n for _, n in stack)))
                elif stack:
                    is_closer = stripped.startswith("}") or re.match(r"end\b", stripped) is not None
                    if is_closer and stack[-1][0] >= indent:
                        # closing line still belongs to the scope; pop right after it
                        self._record(offset, stack)
                        while stack and stack[-1][0] >= indent:
                            stack.pop()
                        self._record(offset + len(line), stack)
                    elif indent_based and not stripped.startswith(_PASSIVE_PREFIXES):
                        changed = False
                        while stack and stack[-1][0] >= indent:
                            stack.pop()
                            changed = True
                        if changed:
                            self._record(offset, stack)
            offset += len(line)

    def path_at(self, pos: int) -> str:
        """Enclosing symbol path at character offset ``pos``."""
        if not self._offsets:
            return ""
        idx = bisect.bisect_right(self._offsets, pos) - 1
        return self._paths[idx] if idx >= 0 else ""

    def definitions_in(self, start: int, end: int, limit: int = 6) -> List[str]:
        """Qualified names of definitions starting inside [start, end)."""
        out: List[str] = []
        for off, name in self._defs:
            if off >= end:
                break
            if off >= start:
                out.append(name)
                if len(out) >= limit:
                    break
        return out


# ── Token length functions ─────────────────────────────────────────────


def _approx_token_len(text: str) -> int:
    # Conservative fallback (~3 chars/token works for mixed Vietnamese/English).
    return max(1, len(text) // 3) if text else 0


@lru_cache(maxsize=8)
def get_length_function(unit: str = "chars", tokenizer: Optional[str] = None) -> Callable[[str], int]:
    """Return a ``len``-like function measuring text in chars or embedding-model tokens.

    Resolution order for ``unit="tokens"``:
      1. HuggingFace ``tokenizers`` for the given model id (e.g. the embedding model).
      2. ``tiktoken`` ``cl100k_base`` (OpenAI-style models).
      3. Approximation (len // 3).
    """
    if (unit or "chars").lower() != "tokens":
        return len

    if tokenizer:
        try:
            from tokenizers import Tokenizer

            tok = Tokenizer.from_pretrained(tokenizer)
            tok.no_truncation()
            tok.no_padding()

            def _hf_len(text: str) -> int:
                return len(tok.encode(text, add_special_tokens=False).ids) if text else 0

            logger.info("Chunk sizing: using HF tokenizer '%s'", tokenizer)
            return _hf_len
        except Exception as e:  # network / unknown model id
            logger.warning("Chunk sizing: HF tokenizer '%s' unavailable (%s); trying tiktoken", tokenizer, e)

    try:
        import tiktoken

        enc = tiktoken.get_encoding("cl100k_base")

        def _tt_len(text: str) -> int:
            return len(enc.encode(text, disallowed_special=())) if text else 0

        logger.info("Chunk sizing: using tiktoken cl100k_base")
        return _tt_len
    except Exception as e:
        logger.warning("Chunk sizing: tiktoken unavailable (%s); using char/3 approximation", e)
        return _approx_token_len
