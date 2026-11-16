"""Tests for per-data-type chunking profiles, structural locators and token sizing."""

from langchain_core.documents import Document

from llm_utils_parser import TextCleaner
from llm_utils_rag.factories.chunking_profiles import detect_content_kind, resolve_chunking_profile
from llm_utils_rag.utils.chunking.parent_child_chunker import ParentChildChunker
from llm_utils_rag.utils.chunking.structure import (
    CodeSymbolIndex,
    find_segment_spans,
    format_locator,
    get_length_function,
    line_range,
    locate_range,
)


def _clear_store():
    ParentChildChunker._shared_parent_store.clear()


# ── Profiles ───────────────────────────────────────────────────────────


def test_detect_content_kind_routes_by_extension():
    assert detect_content_kind("main.py") == {"content_kind": "code", "language": "python"}
    assert detect_content_kind("App.tsx")["language"] == "typescript"
    assert detect_content_kind("report.xlsx")["content_kind"] == "spreadsheet"
    assert detect_content_kind("data.csv")["content_kind"] == "spreadsheet"
    assert detect_content_kind("deck.pptx")["content_kind"] == "presentation"
    assert detect_content_kind("paper.pdf")["content_kind"] == "text"
    assert detect_content_kind("README.md")["content_kind"] == "text"
    assert detect_content_kind("index.html")["content_kind"] == "text"
    assert detect_content_kind("query.sql")["content_kind"] == "code"
    assert detect_content_kind("unknown.bin", file_type="spreadsheet")["content_kind"] == "spreadsheet"


def test_resolve_chunking_profile_tokens_and_overrides():
    cfg = resolve_chunking_profile("main.py", tokenizer="some/model", overrides={"code": {"child_chunk_size": 512}})
    assert cfg["provider"] == "parent_child"
    params = cfg["parent_child"]
    assert params["content_kind"] == "code"
    assert params["language"] == "python"
    assert params["length_unit"] == "tokens"
    assert params["tokenizer"] == "some/model"
    assert params["child_chunk_size"] == 512

    chars = resolve_chunking_profile("notes.txt", length_unit="chars")["parent_child"]
    assert chars["length_unit"] == "chars"
    assert chars["parent_chunk_size"] == 5000 and chars["child_chunk_size"] == 1000
    assert "tokenizer" not in chars


# ── Structure helpers ──────────────────────────────────────────────────


def test_segment_spans_and_locate_range():
    text = "--- Page 1 ---\nAlpha\n\n--- Page 2 ---\nBeta\n\n--- Page 3 ---\nGamma"
    spans = find_segment_spans(text)
    assert [s.value for s in spans] == [1, 2, 3]
    start = text.index("Alpha")
    end = text.index("Beta") + 4
    assert locate_range(spans, start, end) == {"page_start": 1, "page_end": 2}
    assert format_locator({"page_start": 1, "page_end": 2}) == "p.1-2"
    assert format_locator({"sheet_name": "Q1", "line_start": 3, "line_end": 3}) == "sheet:Q1, L3"


def test_line_range():
    text = "a\nb\nc\nd\n"
    assert line_range(text, text.index("b"), text.index("c") + 2) == (2, 3)


def test_length_function_chars_and_fallback():
    assert get_length_function("chars") is len
    fn = get_length_function("tokens", None)  # tiktoken or approximation, never raises
    assert fn("hello world") >= 1


def test_code_symbol_index_python_and_brace_languages():
    py = (
        "import os\n\n"
        "class Pricing:\n"
        "    def tax(self, x):\n"
        "        return x * 0.1\n\n"
        "    def total(self, x):\n"
        "        return x + self.tax(x)\n\n"
        "def helper():\n"
        "    pass\n"
    )
    idx = CodeSymbolIndex(py, "python")
    assert idx.path_at(py.index("return x * 0.1")) == "Pricing > tax"
    assert idx.path_at(py.index("return x + self")) == "Pricing > total"
    assert idx.path_at(py.index("pass")) == "helper"
    assert idx.path_at(py.index("import os")) == ""

    js = (
        "export class Cart {\n"
        "  add(item) { this.items.push(item); }\n"
        "}\n"
        "export const total = (items) => {\n"
        "  return items.length;\n"
        "};\n"
    )
    jidx = CodeSymbolIndex(js, "javascript")
    assert jidx.path_at(js.index("return items")) == "total"

    java = (
        "public class Service {\n"
        "    public int compute(int x) {\n"
        "        return x;\n"
        "    }\n"
        "}\n"
    )
    jv = CodeSymbolIndex(java, "java")
    assert jv.path_at(java.index("return x;")) == "Service > compute"


# ── Chunker behaviour per kind ─────────────────────────────────────────


def test_pdf_page_locators_and_marker_stripping():
    _clear_store()
    pages = [f"--- Page {i} ---\n" + (f"Nội dung trang {i}. " * 40) for i in range(1, 5)]
    text = "\n\n".join(pages)
    doc = Document(page_content=text, metadata={"file_id": "f-pdf", "filename": "a.pdf"})
    chunker = ParentChildChunker(parent_chunk_size=1500, parent_chunk_overlap=0, child_chunk_size=400, child_chunk_overlap=0)
    children = chunker.split_documents([doc])

    assert children
    for c in children:
        assert "--- Page" not in c.page_content
        assert "--- Page" not in c.metadata["parent_content"]
        assert 1 <= c.metadata["page_start"] <= c.metadata["page_end"] <= 4
        assert c.metadata["parent_locator"]["page_start"] <= c.metadata["page_start"]
    assert children[0].metadata["page_start"] == 1
    assert children[-1].metadata["page_end"] == 4


def test_vlm_page_comment_markers():
    _clear_store()
    text = "<!-- Page 1 -->\n# Intro\nHello\n\n<!-- Page 2 -->\n## Detail\nWorld"
    doc = Document(page_content=text, metadata={"file_id": "f-vlm"})
    children = ParentChildChunker(parent_chunk_size=5000, child_chunk_size=30, child_chunk_overlap=0).split_documents([doc])
    assert children[0].metadata["page_start"] == 1
    assert children[-1].metadata["page_end"] == 2
    assert all("<!-- Page" not in c.page_content for c in children)


def test_code_chunks_have_symbols_lines_and_no_fake_headings():
    _clear_store()
    code = (
        "# Utility module\n"
        "import math\n\n\n"
        "class Geometry:\n"
        "    def area(self, r):\n"
        "        # compute area\n"
        "        return math.pi * r * r\n\n"
        "    def perimeter(self, r):\n"
        "        return 2 * math.pi * r\n\n\n"
        "def main():\n"
        "    g = Geometry()\n"
        "    print(g.area(2))\n"
    )
    doc = Document(page_content=code, metadata={"file_id": "f-code", "filename": "geo.py"})
    chunker = ParentChildChunker(
        parent_chunk_size=2000,
        parent_chunk_overlap=0,
        child_chunk_size=120,
        child_chunk_overlap=0,
        config={"content_kind": "code", "language": "python"},
    )
    children = chunker.split_documents([doc])
    assert len(children) >= 2
    for c in children:
        assert c.metadata["content_kind"] == "code"
        assert "Utility module" not in c.metadata["header_path"]  # "# comment" is not a heading
        assert c.metadata["header_path"].startswith("geo.py")
        assert c.metadata["line_start"] <= c.metadata["line_end"]
        assert "page_start" not in c.metadata

    area_chunk = next(c for c in children if "math.pi * r * r" in c.page_content)
    assert "Geometry" in area_chunk.metadata["header_path"]
    first_line = code[: code.index("math.pi * r * r")].count("\n") + 1
    assert area_chunk.metadata["line_start"] <= first_line <= area_chunk.metadata["line_end"]
    main_chunk = next(c for c in children if "print(g.area(2))" in c.page_content)
    assert "main" in main_chunk.metadata["header_path"]
    assert "    print(g.area(2))" in main_chunk.page_content  # indentation preserved


def test_spreadsheet_parents_split_on_sheets_and_repeat_headers():
    _clear_store()
    rows_a = "\n".join(f"| {i} | Item {i} | {i * 10} |" for i in range(1, 120))
    rows_b = "\n".join(f"| {i} | Cost {i} | {i * 3} |" for i in range(1, 10))
    text = (
        "# Spreadsheet: book.xlsx\n- Total Sheets: 2 (Sales, Costs)\n\n"
        "### Sheet: Sales (119 rows, 3 columns)\n\n| ID | Name | Amount |\n| --- | --- | --- |\n" + rows_a + "\n\n"
        "### Sheet: Costs (9 rows, 3 columns)\n\n| ID | Label | Value |\n| --- | --- | --- |\n" + rows_b
    )
    doc = Document(page_content=text, metadata={"file_id": "f-xlsx"})
    chunker = ParentChildChunker(
        parent_chunk_size=1500,
        parent_chunk_overlap=0,
        child_chunk_size=300,
        child_chunk_overlap=0,
        config={"content_kind": "spreadsheet"},
    )
    children = chunker.split_documents([doc])

    sales = [c for c in children if c.metadata.get("sheet_name") == "Sales"]
    costs = [c for c in children if c.metadata.get("sheet_name") == "Costs"]
    assert sales and costs
    # No child mixes the two sheets
    assert not any(c.metadata.get("sheet_names") for c in children if "| Cost " in c.page_content)
    # Every data chunk carries its own table header, even in later parents
    for c in sales:
        if "| Item " in c.page_content:
            assert "| ID | Name | Amount |" in c.page_content
            assert "| ID | Name | Amount |" in c.metadata["parent_content"]
    for c in costs:
        if "| Cost " in c.page_content:
            assert "| ID | Label | Value |" in c.page_content
    assert any(c.metadata["parent_index"] > 0 for c in sales)


def test_csv_header_repeated():
    _clear_store()
    text = "id,name,amount\n" + "\n".join(f"{i},row {i},{i * 2}" for i in range(1, 200))
    doc = Document(page_content=text, metadata={"file_id": "f-csv"})
    children = ParentChildChunker(
        parent_chunk_size=1200, parent_chunk_overlap=0, child_chunk_size=200, child_chunk_overlap=0,
        config={"content_kind": "spreadsheet"},
    ).split_documents([doc])
    assert len(children) > 3
    for c in children:
        assert "id,name,amount" in c.page_content


def test_presentation_slide_locators_and_titles():
    _clear_store()
    slides = [f"--- Slide {i} ---\nTitle {i}\n" + ("bullet text " * 30) for i in range(1, 6)]
    doc = Document(page_content="\n\n".join(slides), metadata={"file_id": "f-ppt"})
    children = ParentChildChunker(
        parent_chunk_size=900, parent_chunk_overlap=0, child_chunk_size=250, child_chunk_overlap=0,
        config={"content_kind": "presentation"},
    ).split_documents([doc])
    assert {c.metadata["slide_start"] for c in children} == {1, 2, 3, 4, 5}
    third = next(c for c in children if c.metadata["slide_start"] == 3)
    assert third.metadata["header_path"].startswith("Slide 3")
    assert "Title 3" in third.metadata["header_path"]
    assert third.page_content.startswith("[Ngữ cảnh: Slide 3")


def test_token_length_function_drives_sizes():
    _clear_store()
    words = " ".join(f"w{i}" for i in range(400))
    doc = Document(page_content=words, metadata={"file_id": "f-tok"})
    word_len = lambda t: len(t.split())  # noqa: E731 - 1 "token" per word
    children = ParentChildChunker(
        parent_chunk_size=200, parent_chunk_overlap=0, child_chunk_size=50, child_chunk_overlap=0,
        config={"length_unit": "tokens"}, length_function=word_len,
    ).split_documents([doc])
    assert len(children) == 8
    assert all(c.metadata["chunk_tokens"] <= 50 for c in children)


def test_stateless_parent_expansion_restores_parent_locator_and_namespaces_ids():
    _clear_store()
    text = "\n\n".join(f"--- Page {i} ---\n" + ("x" * 300) for i in range(1, 4))
    a = ParentChildChunker(parent_chunk_size=5000, child_chunk_size=200, child_chunk_overlap=0).split_documents(
        [Document(page_content=text, metadata={"file_id": "A"})]
    )
    b = ParentChildChunker(parent_chunk_size=5000, child_chunk_size=200, child_chunk_overlap=0).split_documents(
        [Document(page_content=text, metadata={"file_id": "B"})]
    )
    assert a[0].metadata["parent_id"] != b[0].metadata["parent_id"]

    _clear_store()  # simulate a restart: only metadata survives
    child = a[-1]
    parents = ParentChildChunker().expand_to_parents([child])
    assert parents[0].metadata["page_start"] == 1
    assert parents[0].metadata["page_end"] == 3
    assert "parent_locator" not in parents[0].metadata


# ── Cleaner ────────────────────────────────────────────────────────────


def test_cleaner_preserves_code_indentation_and_page_markers():
    cleaner = TextCleaner({})
    code = "def f():\n    if x:\n        return 1\n"
    assert "        return 1" in cleaner.clean(code, file_type="code")
    pdf = "--- Page 1 ---\nHello\n\n7\n\n--- Page 2 ---\nWorld"
    kept = cleaner.clean(pdf, file_type="pdf", preserve_segment_markers=True)
    assert "--- Page 1 ---" in kept and "--- Page 2 ---" in kept
    assert "\n7\n" not in kept  # standalone page number still removed
    dropped = cleaner.clean(pdf, file_type="pdf")
    assert "--- Page" not in dropped
