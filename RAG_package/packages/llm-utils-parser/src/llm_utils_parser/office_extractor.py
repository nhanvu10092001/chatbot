"""Office file extractor — .docx, .pptx, .xlsx with lightweight native fallbacks."""

import logging
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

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
        elif ext in (".xlsx", ".xls"):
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
    def _extract_xlsx(file_path: Path) -> Tuple[str, Dict[str, Any]]:
        """Extract sheets and rows from Excel spreadsheets."""
        try:
            import openpyxl
            wb = openpyxl.load_workbook(str(file_path), data_only=True, read_only=True)
            sheets_out = []
            sheet_names = wb.sheetnames
            for name in sheet_names:
                ws = wb[name]
                rows_out = [f"### Sheet: {name}"]
                for row in ws.iter_rows(values_only=True):
                    if any(cell is not None and str(cell).strip() != "" for cell in row):
                        cells_str = [str(c).strip() if c is not None else "" for c in row]
                        rows_out.append(" | ".join(cells_str))
                if len(rows_out) > 1:
                    sheets_out.append("\n".join(rows_out))
            wb.close()
            return "\n\n".join(sheets_out), {"sheet_names": sheet_names, "sheet_count": len(sheet_names)}
        except ImportError:
            pass

        try:
            from langchain_community.document_loaders import UnstructuredExcelLoader
            loader = UnstructuredExcelLoader(str(file_path))
            documents = loader.load()
            return "\n\n".join(doc.page_content for doc in documents), {}
        except Exception:
            # Pure stdlib XML fallback for .xlsx (xl/sharedStrings.xml + xl/worksheets/sheet*.xml)
            with zipfile.ZipFile(file_path) as zf:
                shared_strings = []
                if "xl/sharedStrings.xml" in zf.namelist():
                    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                    for si in root.iter():
                        if si.tag.endswith("}t") and si.text:
                            shared_strings.append(si.text)
                return "\n".join(shared_strings), {"fallback": "xml"}
