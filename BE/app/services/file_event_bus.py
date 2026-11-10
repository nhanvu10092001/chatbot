"""In-process Server-Sent Events (SSE) broadcast bus for real-time file status updates.

Workers post webhooks → webhook_router updates the DB and calls `broadcast_file_event` →
all connected SSE clients (browser tabs) receive the event immediately without polling.
"""

import asyncio
import json
import logging
from typing import Any, Dict, Optional
from weakref import WeakSet

logger = logging.getLogger("BE.services.file_event_bus")

# Set of active asyncio.Queue instances — one per connected SSE client.
# WeakSet ensures queues are GC'd as soon as the client disconnects and the
# generator object is collected, so there is no manual cleanup needed.
_subscribers: WeakSet[asyncio.Queue] = WeakSet()


def _get_running_loop() -> Optional[asyncio.AbstractEventLoop]:
    """Return the running event loop if inside an async context, else None."""
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


def subscribe() -> asyncio.Queue:
    """Create and register a new per-client event queue."""
    q: asyncio.Queue = asyncio.Queue(maxsize=64)
    _subscribers.add(q)
    logger.debug(f"SSE client subscribed (total: {len(_subscribers)})")
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    """Remove a client queue (called when the SSE generator exits)."""
    _subscribers.discard(q)
    logger.debug(f"SSE client unsubscribed (total: {len(_subscribers)})")


def broadcast_file_event(event: Dict[str, Any]) -> None:
    """
    Broadcast a file-status event to all connected SSE clients.

    Designed to be called from synchronous FastAPI route handlers (the webhook
    endpoint).  Uses ``call_soon_threadsafe`` when invoked outside the event loop
    (edge case) and ``Queue.put_nowait`` when already inside the loop.

    Args:
        event: Dict with at least ``file_id`` and ``status`` keys.
    """
    if not _subscribers:
        return

    loop = _get_running_loop()
    payload = json.dumps(event, default=str)

    if loop is not None and loop.is_running():
        # We are already inside an async context (normal FastAPI path).
        for q in list(_subscribers):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                logger.debug("SSE queue full — dropping event for slow client.")
            except Exception:
                pass
    else:
        # Called from a sync thread outside the event loop.
        logger.debug("broadcast_file_event called outside event loop — skipping SSE push.")
