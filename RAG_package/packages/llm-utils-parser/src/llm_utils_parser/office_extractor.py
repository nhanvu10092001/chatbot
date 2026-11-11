"""Office file extractor — .docx, .pptx, .xlsx with lightweight native fallbacks."""

import logging
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from llm_utils_parser.base import BaseExtractor

logger = logging.getLogger(__name__)


class OfficeExtractor(BaseExtractor):
    """Extract text and structured tables/slides from Microsoft Office files (Word, PowerPoint, Excel)."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}

    def extract(self, file_path: Path, **kwargs) -> Tuple[str, Dict[str, Any]]:
        """Route to the appropriate Office extractor based on extension."""
        ext = file_path.suffix.lower()
        metadata: Dict[str, Any] = {
            "extractor": "office",
            "file_size": file_path.stat().st_size,
            "office_type": ext.lstrip("."),
        }

        if ext in (".docx", ".doc"):
            content, extra = self._extract_docx(file_path)
            metadata.update(extra)
        elif ext in (".pptx", ".ppt"):
            content, extra = self._extract_pptx(file_path)
            metadata.update(extra)
        elif ext in (".xlsx", ".xls", ".xlsm", ".xltx", ".xltm"):
            content, extra = self._extract_xlsx(file_path)
            metadata.update(extra)
        else:
            raise ValueError(f"Unsupported office format: {ext}")

        return content, metadata

    @staticmethod
    def _extract_docx(file_path: Path) -> Tuple[str, Dict[str, Any]]:
        """Extract text and tables from Word documents."""
        try:
            import docx  # python-docx
            doc = docx.Document(str(file_path))
            parts = []
            for p in doc.paragraphs:
                if p.text.strip():
                    parts.append(p.text.strip())
            for t_idx, table in enumerate(doc.tables, 1):
                rows_str = []
                for row in table.rows:
                    cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                    rows_str.append(" | ".join(cells))
                if rows_str:
                    parts.append(f"[Table {t_idx}]\n" + "\n".join(rows_str))
            return "\n\n".join(parts), {"paragraphs": len(doc.paragraphs), "tables": len(doc.tables)}
        except ImportError:
            pass

        try:
            from langchain_community.document_loaders import UnstructuredWordDocumentLoader
            loader = UnstructuredWordDocumentLoader(str(file_path))
            documents = loader.load()
            return "\n\n".join(doc.page_content for doc in documents), {}
        except Exception:
            # Pure stdlib XML fallback for .docx (which is a ZIP containing word/document.xml)
            parts = []
            with zipfile.ZipFile(file_path) as zf:
                if "word/document.xml" in zf.namelist():
                    xml_bytes = zf.read("word/document.xml")
                    root = ET.fromstring(xml_bytes)
                    for elem in root.iter():
                        if elem.tag.endswith("}t") and elem.text:
                            parts.append(elem.text)
                        elif elem.tag.endswith("}p"):
                            parts.append("\n")
            return "".join(parts).strip(), {"fallback": "xml"}

    @staticmethod
    def _extract_pptx(file_path: Path) -> Tuple[str, Dict[str, Any]]:
        """Extract text slide-by-slide from PowerPoint presentations."""
        try:
            from pptx import Presentation
            prs = Presentation(str(file_path))
            slides_out = []
            for idx, slide in enumerate(prs.slides, 1):
                slide_lines = [f"--- Slide {idx} ---"]
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False):
                        text = shape.text_frame.text.strip()
                        if text:
                            slide_lines.append(text)
                    if getattr(shape, "has_table", False):
                        for row in shape.table.rows:
                            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                            slide_lines.append(" | ".join(cells))
                slides_out.append("\n".join(slide_lines))
            return "\n\n".join(slides_out), {"slide_count": len(prs.slides)}
        except ImportError:
            pass

        try:
            from langchain_community.document_loaders import UnstructuredPowerPointLoader
            loader = UnstructuredPowerPointLoader(str(file_path))
            documents = loader.load()
            return "\n\n".join(doc.page_content for doc in documents), {}
        except Exception:
            # Pure stdlib XML fallback for .pptx (ppt/slides/slide*.xml)
            slides_out = []
            with zipfile.ZipFile(file_path) as zf:
                slide_files = sorted(
                    n for n in zf.namelist()
                    if n.startswith("ppt/slides/slide") and n.endswith(".xml")
                )
                for idx, sname in enumerate(slide_files, 1):
                    root = ET.fromstring(zf.read(sname))
                    texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
                    if texts:
                        slides_out.append(f"--- Slide {idx} ---\n" + " ".join(texts))
            return "\n\n".join(slides_out), {"slide_count": len(slides_out), "fallback": "xml"}

    @staticmethod
    def _rows_to_markdown(
        raw_rows: List[List[Any]], max_rows: int = 1000, max_cols: int = 50
    ) -> Tuple[str, int, int, List[str]]:
        """Convert a 2D grid of values into a clean, compliant Markdown table."""
        if not raw_rows:
            return "", 0, 0, []

        # 1. Filter out completely empty rows
        filtered_rows = []
        for r in raw_rows:
            if any(c is not None and str(c).strip() != "" for c in r):
                filtered_rows.append(r)

        if not filtered_rows:
            return "", 0, 0, []

        # 2. Determine max column width across rows (up to max_cols)
        max_c = 0
        cleaned_rows = []
        for r in filtered_rows[:max_rows]:
            trimmed = list(r[:max_cols])
            while trimmed and (trimmed[-1] is None or str(trimmed[-1]).strip() == ""):
                trimmed.pop()
            cleaned_rows.append(trimmed)
            if len(trimmed) > max_c:
                max_c = len(trimmed)

        if max_c == 0:
            return "", 0, 0, []

        # 3. Normalize all rows to max_c columns and sanitize cell strings
        norm_rows = []
        for r in cleaned_rows:
            cells = []
            for c in r:
                if c is None:
                    cells.append("")
                else:
                    s = str(c).replace("\r\n", " ").replace("\n", " ").replace("|", "\\|").strip()
                    cells.append(s)
            if len(cells) < max_c:
                cells.extend([""] * (max_c - len(cells)))
            norm_rows.append(cells)

        header = norm_rows[0]
        separator = ["---"] * max_c
        table_lines = [
            "| " + " | ".join(header) + " |",
            "| " + " | ".join(separator) + " |",
        ]
        for row in norm_rows[1:]:
            table_lines.append("| " + " | ".join(row) + " |")

        if len(filtered_rows) > max_rows:
            table_lines.append(f"\n*[Note: Sheet has {len(filtered_rows)} rows. First {max_rows} rows displayed]*")

        return "\n".join(table_lines), len(filtered_rows), max_c, header

    @staticmethod
    def _extract_xlsx(file_path: Path) -> Tuple[str, Dict[str, Any]]:
        """Extract sheets, structured markdown tables, and metadata from Excel spreadsheets (.xlsx, .xls, .xlsm)."""
        ext = file_path.suffix.lower()

        # Strategy 1: openpyxl with cell unmerging & formatting (for .xlsx / .xlsm)
        if ext in (".xlsx", ".xlsm", ".xltx", ".xltm"):
            try:
                import openpyxl

                wb = openpyxl.load_workbook(str(file_path), data_only=True)
                sheet_names = list(wb.sheetnames)
                sheets_output = []
                sheets_summary = []
                total_extracted_rows = 0

                for sname in sheet_names:
                    ws = wb[sname]
                    # Unmerge cells and forward-fill top-left value so child cells aren't None
                    if hasattr(ws, "merged_cells") and ws.merged_cells:
                        for merge_range in list(ws.merged_cells.ranges):
                            min_col, min_row, max_col, max_row = merge_range.bounds
                            top_val = ws.cell(row=min_row, column=min_col).value
                            try:
                                ws.unmerge_cells(
                                    start_row=min_row,
                                    start_column=min_col,
                                    end_row=max_row,
                                    end_column=max_col,
                                )
                                for r in range(min_row, max_row + 1):
                                    for c in range(min_col, max_col + 1):
                                        ws.cell(row=r, column=c).value = top_val
                            except Exception:
                                pass

                    raw_rows = []
                    for row in ws.iter_rows(values_only=True):
                        raw_rows.append(list(row))

                    md_table, r_count, c_count, headers = OfficeExtractor._rows_to_markdown(raw_rows)
                    if r_count > 0:
                        total_extracted_rows += r_count
                        sheets_summary.append({
                            "name": sname,
                            "rows": r_count,
                            "columns": c_count,
                            "headers": headers,
                        })
                        sheets_output.append(
                            f"### Sheet: {sname} ({r_count} rows, {c_count} columns)\n\n{md_table}"
                        )

                wb.close()

                if sheets_output:
                    summary_header = [
                        f"# Spreadsheet: {file_path.name}",
                        f"- Total Sheets: {len(sheet_names)} ({', '.join(sheet_names)})",
                        f"- Total Rows: {total_extracted_rows}",
                        "",
                    ]
                    full_text = "\n".join(summary_header) + "\n\n".join(sheets_output)
                    return full_text, {
                        "sheet_names": sheet_names,
                        "sheet_count": len(sheet_names),
                        "total_rows": total_extracted_rows,
                        "sheets_summary": sheets_summary,
                        "extractor_engine": "openpyxl",
                    }
            except Exception as e:
                logger.debug(f"openpyxl extraction fallback for {file_path}: {e}")

        # Strategy 2: Pandas fallback (handles both .xlsx and .xls via xlrd/openpyxl)
        try:
            import pandas as pd

            excel_engine = "xlrd" if ext == ".xls" else None
            excel_file = pd.ExcelFile(str(file_path), engine=excel_engine)
            sheet_names = list(excel_file.sheet_names)
            sheets_output = []
            sheets_summary = []
            total_extracted_rows = 0

            for sname in sheet_names:
                df = pd.read_excel(excel_file, sheet_name=sname)
                df = df.dropna(how="all").dropna(axis=1, how="all")
                r_count = len(df)
                c_count = len(df.columns)
                if r_count > 0 or c_count > 0:
                    total_extracted_rows += r_count
                    headers = [str(col).strip() for col in df.columns]
                    sheets_summary.append({
                        "name": sname,
                        "rows": r_count,
                        "columns": c_count,
                        "headers": headers,
                    })
                    raw_rows = [headers]
                    for _, row in df.head(1000).iterrows():
                        raw_rows.append(list(row.values))
                    md_table, _, _, _ = OfficeExtractor._rows_to_markdown(raw_rows)
                    if len(df) > 1000:
                        md_table += f"\n\n*[Note: Sheet '{sname}' has {len(df)} rows. First 1000 rows shown]*"
                    sheets_output.append(
                        f"### Sheet: {sname} ({r_count} rows, {c_count} columns)\n\n{md_table}"
                    )

            if sheets_output:
                summary_header = [
                    f"# Spreadsheet: {file_path.name}",
                    f"- Total Sheets: {len(sheet_names)} ({', '.join(sheet_names)})",
                    f"- Total Rows: {total_extracted_rows}",
                    "",
                ]
                full_text = "\n".join(summary_header) + "\n\n".join(sheets_output)
                return full_text, {
                    "sheet_names": sheet_names,
                    "sheet_count": len(sheet_names),
                    "total_rows": total_extracted_rows,
                    "sheets_summary": sheets_summary,
                    "extractor_engine": "pandas",
                }
        except Exception as e:
            logger.debug(f"pandas Excel extraction fallback for {file_path}: {e}")

        # Strategy 3: Unstructured fallback
        try:
            from langchain_community.document_loaders import UnstructuredExcelLoader

            loader = UnstructuredExcelLoader(str(file_path))
            documents = loader.load()
            text = "\n\n".join(doc.page_content for doc in documents)
            if text.strip():
                return text, {"extractor_engine": "unstructured"}
        except Exception:
            pass

        # Strategy 4: Pure XML fallback for valid ZIP files (guard with is_zipfile)
        if zipfile.is_zipfile(file_path):
            try:
                with zipfile.ZipFile(file_path) as zf:
                    shared_strings = []
                    if "xl/sharedStrings.xml" in zf.namelist():
                        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                        for si in root.iter():
                            if si.tag.endswith("}t") and si.text:
                                shared_strings.append(si.text)
                    if shared_strings:
                        return "\n".join(shared_strings), {"fallback": "xml"}
            except Exception:
                pass

        return "", {"error": f"Failed to extract spreadsheet content from {file_path.name}"}
