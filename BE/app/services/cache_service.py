"""Semantic Cache Service for high-speed query response caching."""

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional
import numpy as np
from sqlalchemy import text

from app.database import SessionLocal, engine
from app.models import SemanticQueryCache

logger = logging.getLogger("BE.services.cache_service")

# Auto-create the table if not present
try:
    SemanticQueryCache.__table__.create(bind=engine, checkfirst=True)
except Exception as e:
    logger.debug(f"Cache table check/creation skipped: {e}")


def _cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    norm_a = np.linalg.norm(vec_a)
    norm_b = np.linalg.norm(vec_b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


class SemanticCacheService:
    """Provides semantic query lookup via vector cosine similarity and cache invalidation."""

    def __init__(self, similarity_threshold: float = 0.95, max_entries: int = 500):
        self.similarity_threshold = similarity_threshold
        self.max_entries = max_entries

    async def get(self, query: str) -> Optional[Dict[str, Any]]:
        """Look up query in the semantic cache. Returns cached hit if similarity >= threshold."""
        clean_query = query.strip()
        if not clean_query:
            return None

        from app.services.registry import get_services
        services = get_services()
        embeddings_model = services.embeddings

        try:
            # Generate query embedding
            if hasattr(embeddings_model, "aembed_query"):
                query_vec = await embeddings_model.aembed_query(clean_query)
            else:
                query_vec = await asyncio.to_thread(embeddings_model.embed_query, clean_query)
            query_arr = np.array(query_vec, dtype=np.float32)
        except Exception as e:
            logger.warning(f"Failed to embed query for semantic cache check: {e}")
            return None

        def _lookup_sync() -> Optional[Dict[str, Any]]:
            db = SessionLocal()
            try:
                records = (
                    db.query(SemanticQueryCache)
                    .order_by(SemanticQueryCache.id.desc())
                    .limit(self.max_entries)
                    .all()
                )
                if not records:
                    return None

                best_sim = -1.0
                best_match: Optional[SemanticQueryCache] = None

                for rec in records:
                    try:
                        cached_vec = np.array(json.loads(rec.embedding_json), dtype=np.float32)
                        sim = _cosine_similarity(query_arr, cached_vec)
                        if sim > best_sim:
                            best_sim = sim
                            best_match = rec
                    except Exception:
                        continue

                if best_match and best_sim >= self.similarity_threshold:
                    logger.info(
                        f"Semantic cache HIT (similarity={best_sim:.4f} >= {self.similarity_threshold}): "
                        f"'{clean_query}' matched '{best_match.query}'"
                    )
                    citations = []
                    if best_match.citations_json:
                        try:
                            citations = json.loads(best_match.citations_json)
                        except Exception:
                            citations = []
                    return {
                        "query": best_match.query,
                        "response": best_match.response,
                        "citations": citations,
                        "similarity": round(best_sim, 4),
                    }

                logger.debug(f"Semantic cache MISS for '{clean_query}' (best similarity={best_sim:.4f})")
                return None
            except Exception as e:
                logger.warning(f"Error querying semantic cache: {e}")
                return None
            finally:
                db.close()

        return await asyncio.to_thread(_lookup_sync)

    async def set(
        self,
        query: str,
        response: str,
        citations: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        """Store query, response, and citations in the semantic cache."""
        clean_query = query.strip()
        clean_response = response.strip()
        if not clean_query or not clean_response:
            return

        from app.services.registry import get_services
        services = get_services()
        embeddings_model = services.embeddings

        try:
            if hasattr(embeddings_model, "aembed_query"):
                query_vec = await embeddings_model.aembed_query(clean_query)
            else:
                query_vec = await asyncio.to_thread(embeddings_model.embed_query, clean_query)
        except Exception as e:
            logger.warning(f"Failed to embed query for semantic cache store: {e}")
            return

        def _store_sync() -> None:
            db = SessionLocal()
            try:
                citations_str = json.dumps(citations or [])
                embedding_str = json.dumps(query_vec)

                entry = SemanticQueryCache(
                    query=clean_query,
                    embedding_json=embedding_str,
                    response=clean_response,
                    citations_json=citations_str,
                )
                db.add(entry)
                db.commit()
                logger.info(f"Cached query '{clean_query}' in semantic cache.")
            except Exception as e:
                db.rollback()
                logger.warning(f"Error saving to semantic cache: {e}")
            finally:
                db.close()

        await asyncio.to_thread(_store_sync)

    def invalidate(self) -> None:
        """Clear all entries from the semantic cache."""
        db = SessionLocal()
        try:
            deleted_count = db.query(SemanticQueryCache).delete()
            db.commit()
            logger.info(f"Invalidated semantic cache ({deleted_count} entries removed).")
        except Exception as e:
            db.rollback()
            logger.warning(f"Failed to invalidate semantic cache: {e}")
        finally:
            db.close()


_cache_service_instance: Optional[SemanticCacheService] = None


def get_cache_service() -> SemanticCacheService:
    global _cache_service_instance
    if _cache_service_instance is None:
        from app.services.registry import get_services
        cfg = get_services().rag_config.get("semantic_cache", {})
        threshold = float(cfg.get("similarity_threshold", 0.95))
        max_entries = int(cfg.get("max_entries", 500))
        _cache_service_instance = SemanticCacheService(
            similarity_threshold=threshold,
            max_entries=max_entries,
        )
    return _cache_service_instance
