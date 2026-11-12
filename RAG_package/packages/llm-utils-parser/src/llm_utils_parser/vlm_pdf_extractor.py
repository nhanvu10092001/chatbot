"""VLM-powered PDF extractor — converts PDF page images into structured Markdown with LaTeX math preservation."""

from __future__ import annotations

import asyncio
import base64
import concurrent.futures
import io
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

VLM_EXTRACTION_PROMPT = """Bạn là chuyên gia số hóa tài liệu khoa học, học thuật và kỹ thuật.
Nhiệm vụ của bạn là trích xuất toàn bộ văn bản và công thức từ hình ảnh trang tài liệu này thành định dạng Markdown chuẩn xác.

QUY TẮC BẮT BUỘC:
1. Trích xuất đầy đủ toàn bộ nội dung theo thứ tự đọc tự nhiên. Tuyệt đối không tóm tắt hay lược bỏ.
2. Công thức toán học (Math & Matrices):
   - Công thức nội dòng (inline math) PHẢI nằm trong dấu $...$ (ví dụ: $x \\in \\mathbb{R}^n$, $a_i^\\top x \\le b_i$).
   - Công thức dạng khối (display math), hệ phương trình, định nghĩa tập nghiệm PHẢI nằm trong $$...$$.
   - Ma trận và vector PHẢI được viết bằng cú pháp LaTeX chuẩn (ví dụ: \\begin{bmatrix} ... \\end{bmatrix} hoặc \\begin{pmatrix} ... \\end{pmatrix}). Giữ nguyên các hàng, cột và ký hiệu chuyển vị (\\top hoặc T).
   - Bảo toàn các chỉ số dưới (subscript), chỉ số trên (superscript), ký hiệu logic (\\forall, \\exists, \\le, \\ge, \\in, \\dots).
3. Bảng biểu: Sử dụng bảng chuẩn GitHub Flavored Markdown (| Cột 1 | Cột 2 |).
4. Phân cấp tiêu đề: Sử dụng dấu thăng (#, ##, ###) tương ứng với cấu trúc phân cấp của trang.
5. Tiếng Việt & Ngôn ngữ: Tự động sửa các lỗi dính chữ hoặc lỗi khoảng trắng do kerning/font (ví dụ: 'sốhữu' -> 'số hữu', 'Đểthuận' -> 'Để thuận', 'sửdụng' -> 'sử dụng').
6. ĐỊNH DẠNG ĐẦU RA: Chỉ trả về nội dung Markdown thuần túy. Không bọc thêm khối ```markdown ... ``` bên ngoài, không thêm lời chào, giải thích hay nhận xét."""


def _clean_markdown_output(text: str) -> str:
    """Strip any accidental outer markdown fences or surrounding chatter."""
    cleaned = text.strip()
    # Remove leading ```markdown or ```
    cleaned = re.sub(r"^```(?:markdown)?\s*\n", "", cleaned, flags=re.IGNORECASE)
    # Remove trailing ```
    cleaned = re.sub(r"\n```\s*$", "", cleaned)
    return cleaned.strip()


class VLMPDFExtractor:
    """Extracts text from PDF documents using a Vision-Language Model (VLM).

    Converts each PDF page into an image at high DPI, invokes the VLM with
    specialized instructions to retain LaTeX formulas, matrices, tables, and
    Vietnamese orthography, using asyncio with bounded concurrency (default 8 coroutines),
    and falls back gracefully to digital text per-page if a model error occurs.
    """

    def __init__(
        self,
        llm: Optional[Any] = None,
        llm_config: Optional[Dict[str, Any]] = None,
        dpi: int = 150,
        max_concurrency: int = 8,
        max_pages: int = 200,
        timeout: float = 45.0,
    ):
        self.llm = llm
        self.llm_config = llm_config
        self.dpi = dpi
        self.max_concurrency = max(1, max_concurrency)
        self.max_pages = max_pages
        self.timeout = timeout
        self._circuit_broken = False

    def _get_llm(self):
        if self.llm is not None:
            return self.llm
        if self.llm_config:
            try:
                from llm_utils_llm import LLMFactory

                self.llm = LLMFactory.create_llm(self.llm_config)
                return self.llm
            except Exception as e:
                logger.error(f"Failed to create LLM for VLMPDFExtractor: {e}")
                raise
        raise ValueError("Neither LLM instance nor valid llm_config provided to VLMPDFExtractor.")

    async def _aprocess_single_page(
        self,
        semaphore: asyncio.Semaphore,
        page_num: int,
        img_bytes: bytes,
        fallback_text: str,
    ) -> Tuple[int, str, bool]:
        """Invoke VLM asynchronously for a single page image under a concurrency semaphore."""
        if self._circuit_broken:
            return page_num, fallback_text.strip(), False

        async with semaphore:
            if self._circuit_broken:
                return page_num, fallback_text.strip(), False

            llm = self._get_llm()
            b64_img = base64.b64encode(img_bytes).decode("utf-8")

            from langchain_core.messages import HumanMessage

            msg = HumanMessage(
                content=[
                    {"type": "text", "text": VLM_EXTRACTION_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64_img}"},
                    },
                ]
            )

            try:
                # Prefer async ainvoke if available, otherwise dispatch invoke to thread
                if hasattr(llm, "ainvoke"):
                    coro = llm.ainvoke([msg])
                else:
                    coro = asyncio.to_thread(llm.invoke, [msg])

                resp = await asyncio.wait_for(coro, timeout=self.timeout)

                content = resp.content
                if isinstance(content, list):
                    parts = []
                    for block in content:
                        if isinstance(block, str):
                            parts.append(block)
                        elif isinstance(block, dict) and block.get("type") == "text":
                            parts.append(str(block.get("text", "")))
                    raw_text = "\n".join(parts)
                else:
                    raw_text = content if isinstance(content, str) else str(content)

                cleaned = _clean_markdown_output(raw_text)
                if cleaned:
                    return page_num, cleaned, True
            except Exception as e:
                err_msg = str(e).lower()
                is_connection_error = (
                    "connection error" in err_msg
                    or "connect error" in err_msg
                    or "failed to connect" in err_msg
                    or "timed out" in err_msg
                    or "timeout" in err_msg
                    or isinstance(e, (asyncio.TimeoutError, ConnectionError, TimeoutError))
                )
                if is_connection_error and not self._circuit_broken:
                    self._circuit_broken = True
                    logger.warning(
                        f"VLM circuit breaker tripped due to connection failure: {e}. "
                        "Immediately falling back all remaining pages to digital text without blocking."
                    )
                else:
                    logger.warning(
                        f"VLM async parse failed for page {page_num}: {e}, using fallback digital text"
                    )

            return page_num, fallback_text.strip(), False

    async def aextract_bytes(
        self, pdf_bytes: bytes, filename: str = "document.pdf"
    ) -> Tuple[str, Dict[str, Any]]:
        """Asynchronously extract structured Markdown from PDF bytes via VLM using asyncio concurrency."""
        import fitz  # PyMuPDF

        self._circuit_broken = False
        t0 = time.perf_counter()
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = min(len(doc), self.max_pages)

        logger.info(
            f"Starting async VLM PDF extraction for '{filename}' ({total_pages} pages, "
            f"dpi={self.dpi}, coroutine_concurrency={self.max_concurrency})..."
        )

        pages_payload: List[Tuple[int, bytes, str]] = []
        for i in range(total_pages):
            page = doc[i]
            page_num = i + 1
            pix = page.get_pixmap(dpi=self.dpi)
            img_bytes = pix.tobytes("png")
            fallback_text = page.get_text()
            pages_payload.append((page_num, img_bytes, fallback_text))

        doc.close()

        semaphore = asyncio.Semaphore(self.max_concurrency)
        tasks = [
            self._aprocess_single_page(semaphore, p_num, img_b, fb)
            for p_num, img_b, fb in pages_payload
        ]

        page_results = await asyncio.gather(*tasks)

        # Sort results strictly by page number
        page_results.sort(key=lambda r: r[0])

        ordered_page_contents = []
        vlm_success_count = 0
        fallback_count = 0

        for p_num, text, is_success in page_results:
            if is_success:
                vlm_success_count += 1
            else:
                fallback_count += 1
            if text:
                ordered_page_contents.append(f"<!-- Page {p_num} -->\n{text}")

        full_markdown = "\n\n".join(ordered_page_contents)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

        model_name = getattr(self.llm, "model_name", None) or getattr(
            self.llm, "model", None
        )
        if not model_name and self.llm_config:
            model_name = self.llm_config.get("model", "unknown")

        meta = {
            "extractor": "vlm_pdf",
            "model": str(model_name or "vlm"),
            "pages": total_pages,
            "vlm_success_count": vlm_success_count,
            "fallback_count": fallback_count,
            "coroutine_concurrency": self.max_concurrency,
            "extraction_time_ms": elapsed_ms,
            "ocr_used": True,
            "char_count": len(full_markdown),
        }

        logger.info(
            f"Async VLM PDF extraction completed for '{filename}': {vlm_success_count}/{total_pages} pages parsed via VLM, "
            f"{fallback_count} fallbacks in {elapsed_ms}ms (concurrency={self.max_concurrency})."
        )

        return full_markdown, meta

    def extract_bytes(
        self, pdf_bytes: bytes, filename: str = "document.pdf"
    ) -> Tuple[str, Dict[str, Any]]:
        """Synchronous wrapper for aextract_bytes, safe to call from sync workers or async event loops."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(
                    asyncio.run, self.aextract_bytes(pdf_bytes, filename=filename)
                ).result()
        else:
            return asyncio.run(self.aextract_bytes(pdf_bytes, filename=filename))

    async def aextract_file(self, file_path: Path) -> Tuple[str, Dict[str, Any]]:
        """Asynchronously extract structured Markdown from a PDF file path."""
        with open(file_path, "rb") as f:
            pdf_bytes = f.read()
        return await self.aextract_bytes(pdf_bytes, filename=file_path.name)

    def extract_file(self, file_path: Path) -> Tuple[str, Dict[str, Any]]:
        """Synchronously extract structured Markdown from a PDF file path."""
        with open(file_path, "rb") as f:
            pdf_bytes = f.read()
        return self.extract_bytes(pdf_bytes, filename=file_path.name)
