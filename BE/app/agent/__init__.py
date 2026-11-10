"""Agent package public API. All access is lazy-initialized via PEP 562."""

from app.agent.graph import get_compiled_graph
from app.services.registry import get_services


def __getattr__(name):
    if name == "compiled_graph":
        return get_compiled_graph()
    if name == "indexing_service":
        return get_services().indexing_service
    if name == "query_service":
        return get_services().query_service
    if name == "deletion_service":
        return get_services().deletion_service
    if name == "llm":
        return getattr(get_services(), "llm", None)
    raise AttributeError(f"module 'app.agent' has no attribute '{name}'")
