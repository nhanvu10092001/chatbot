"""Query Router Service — fast intent and complexity routing for chat queries."""

import logging
import re
from typing import Literal, Optional
from pydantic import BaseModel

logger = logging.getLogger("BE.services.router_service")

# Common conversational greetings & pleasantries (Vietnamese & English)
_CONVERSATIONAL_PATTERNS = [
    r"^(xin\s+)?chào(\s+(bạn|cậu|ad|bot|ai))?[\s!\.\?]*$",
    r"^(hello|hi|hey|howdy|hola|greetings)[\s!\.\?]*$",
    r"^(good\s+(morning|afternoon|evening|night))[\s!\.\?]*$",
    r"^(bạn|cậu)\s+(là\s+ai|tên\s+là\s+gì|có\s+thể\s+làm\s+gì)[\s!\.\?]*$",
    r"^(who\s+are\s+you|what\s+can\s+you\s+do|what\s+is\s+your\s+name)[\s!\.\?]*$",
    r"^(cảm\s+ơn|thanks?|thank\s+you(\s+very\s+much)?)[\s!\.\?]*$",
    r"^(tạm\s+biệt|hẹn\s+gặp\s+lại|bye(\s+bye)?)[\s!\.\?]*$",
    r"^(ok|okay|oke|yes|no|không|được\s+rồi)[\s!\.\?]*$",
]

_COMPILED_PATTERNS = [re.compile(p, re.IGNORECASE) for p in _CONVERSATIONAL_PATTERNS]


class RouteResult(BaseModel):
    route: Literal["direct", "rag"]
    reason: str


class QueryRouterService:
    """Classifies user queries to decide whether to bypass RAG tools or run full Agentic RAG."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled

    def route(self, query: str) -> RouteResult:
        """Route the user query to 'direct' (LLM conversation) or 'rag' (knowledge base search)."""
        if not self.enabled:
            return RouteResult(route="rag", reason="router_disabled")

        clean = query.strip()
        if not clean:
            return RouteResult(route="direct", reason="empty_query")

        # Fast Regex Pattern Check
        for pattern in _COMPILED_PATTERNS:
            if pattern.match(clean):
                logger.info(f"Router: Fast-routed '{clean}' to direct conversation.")
                return RouteResult(route="direct", reason="conversational_intent")

        # Very short queries without document keywords
        doc_keywords = ["file", "tài liệu", "báo cáo", "hợp đồng", "doc", "pdf", "trang", "tìm", "search", "nội dung"]
        has_doc_kw = any(kw in clean.lower() for kw in doc_keywords)

        if len(clean) < 15 and not has_doc_kw and not clean.endswith("?"):
            logger.info(f"Router: Routed short query '{clean}' to direct conversation.")
            return RouteResult(route="direct", reason="short_non_factual")

        return RouteResult(route="rag", reason="informational_or_rag_task")


_router_instance: Optional[QueryRouterService] = None


def get_router_service() -> QueryRouterService:
    global _router_instance
    if _router_instance is None:
        from app.services.registry import get_services
        cfg = get_services().rag_config.get("query_router", {})
        enabled = cfg.get("enabled", True)
        _router_instance = QueryRouterService(enabled=enabled)
    return _router_instance
