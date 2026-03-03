"""AbstractServiceTool — Template Method + Strategy Pattern for MQ dispatch tools.

Design Patterns:
    - Template Method: execute() defines the fixed flow, subclass overrides build_payload/parse_result
    - Strategy Pattern: ResultStrategy determines how results are retrieved

Mirrors AbstractConsumer in mq_packages:
    AbstractConsumer.start()    ↔ AbstractServiceTool.execute()     (template — don't override)
    AbstractConsumer._process() ↔ build_payload() + parse_result()  (abstract — must override)
"""

import time
from abc import abstractmethod
from typing import Any
from uuid import uuid4

from pydantic import BaseModel

from .base_tool import AbstractBaseTool
from .result_strategy import ResultStrategy


class AbstractServiceTool(AbstractBaseTool):
    """Base class for tools that dispatch work via message queue and wait for results.

    Subclass contract:
        MUST override:
            - name, description, input_schema (from AbstractBaseTool)
            - queue_name: str
            - result_strategy: ResultStrategy
            - build_payload(**kwargs) -> dict
            - parse_result(raw: dict) -> Any

        MAY override:
            - pre_dispatch(**kwargs) -> dict   (hook before dispatch, e.g. upload to S3)
            - timeout: int                     (polling timeout, default 60s)
            - webhook_url: str | None          (for REDIS_POLL strategy)
            - poll_config: dict                (for MONGODB_POLL strategy)

        DO NOT override:
            - execute(**kwargs)                (template method)
    """

    # ── Abstract config (subclass MUST define) ──────────────────────────

    @property
    @abstractmethod
    def queue_name(self) -> str:
        """MQ queue/topic name to publish the job to."""
        raise NotImplementedError

    @property
    @abstractmethod
    def result_strategy(self) -> ResultStrategy:
        """How to retrieve the result after dispatch."""
        raise NotImplementedError

    # ── Abstract methods (subclass MUST implement) ──────────────────────

    @abstractmethod
    def build_payload(self, **kwargs) -> dict:
        """Build the MQ message payload from tool inputs.

        Only include fields the consumer expects. Do NOT add request_id
        or webhook — those are injected automatically by execute().

        Args:
            **kwargs: Merged tool inputs + pre_dispatch() extra fields.

        Returns:
            dict: JSON-serializable payload for the consumer.
        """
        raise NotImplementedError

    @abstractmethod
    def parse_result(self, raw: dict) -> Any:
        """Transform raw result from polling into the tool's output.

        Args:
            raw: Raw result dict from Redis/MongoDB/fire-and-forget.

        Returns:
            Structured result for the agent.
        """
        raise NotImplementedError

    # ── Optional hooks (subclass MAY override) ──────────────────────────

    async def pre_dispatch(self, **kwargs) -> dict:
        """Hook: run before dispatch. Override for pre-processing (e.g., upload to S3).

        Returns:
            dict: Extra fields to merge into kwargs before build_payload().
        """
        return {}

    @property
    def timeout(self) -> int:
        """Polling timeout in seconds. Override for longer-running tasks."""
        return 60

    @property
    def poll_interval(self) -> float:
        """Polling interval in seconds between checks."""
        return 1.0

    @property
    def webhook_url(self) -> str | None:
        """Webhook URL for REDIS_POLL strategy. Override per service."""
        return None

    @property
    def poll_config(self) -> dict:
        """Config for MONGODB_POLL strategy.

        Expected keys:
            - db_name: str          (MongoDB database name)
            - collection: str       (MongoDB collection name)
            - id_field: str         (field name to match, e.g. "image_id")
            - status_field: str     (dot-notation path, e.g. "ocr_result.re_inv_ocr_status")
            - done_value: str       (value indicating completion, default "processed")
        """
        return {}

    # ── Template Method (DO NOT override) ───────────────────────────────

    async def execute(self, **kwargs) -> Any:
        """Execute the full dispatch-poll-parse flow.

        This is the Template Method — the fixed algorithm that calls
        the abstract/hook methods in order. Do NOT override this.

        Flow:
            1. pre_dispatch()   → optional pre-processing
            2. build_payload()  → construct MQ message
            3. inject tracking  → request_id/webhook for REDIS_POLL
            4. send to MQ       → via producer
            5. poll result      → strategy-dependent
            6. parse_result()   → transform raw → structured output
        """
        from ..core.clients import get_producer
        from ..core.polling import poll_mongodb, poll_redis

        # 1. Pre-dispatch hook
        extra = await self.pre_dispatch(**kwargs)
        merged = {**kwargs, **extra}

        # 2. Build payload
        payload = self.build_payload(**merged)

        # 3. Inject tracking fields based on strategy
        request_id = None
        if self.result_strategy == ResultStrategy.REDIS_POLL:
            request_id = f"{str(uuid4())}-{time.time()}"
            payload["request_id"] = request_id
            if self.webhook_url:
                payload["webhook"] = self.webhook_url

        # 4. Dispatch to MQ
        producer = get_producer(self.queue_name)
        producer.send(value=payload)

        # 5. Wait for result based on strategy
        if self.result_strategy == ResultStrategy.REDIS_POLL:
            raw = await poll_redis(
                request_id=request_id,
                timeout=self.timeout,
                interval=self.poll_interval,
            )
            return self.parse_result(raw)

        elif self.result_strategy == ResultStrategy.MONGODB_POLL:
            cfg = self.poll_config
            id_value = merged.get(cfg.get("id_field", "image_id"))
            raw = await poll_mongodb(
                db_name=cfg.get("db_name", ""),
                collection_name=cfg.get("collection", ""),
                id_field=cfg.get("id_field", "image_id"),
                id_value=id_value,
                status_field=cfg.get("status_field", ""),
                done_value=cfg.get("done_value", "processed"),
                timeout=self.timeout,
                interval=self.poll_interval,
            )
            return self.parse_result(raw)

        else:  # FIRE_AND_FORGET
            return self.parse_result({"status": "dispatched", **payload})
