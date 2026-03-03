"""AbstractQueryTool — For tools that query databases/storage directly.

No MQ dispatch, no polling. Executes synchronously and returns immediately.
Examples: get trending movies, get image metadata, get OCR results.
"""

from abc import abstractmethod
from typing import Any

from .base_tool import AbstractBaseTool


class AbstractQueryTool(AbstractBaseTool):
    """Base class for tools that query a data source directly.

    Subclass contract:
        MUST override:
            - name, description, input_schema (from AbstractBaseTool)
            - query(**kwargs) -> Any

        DO NOT override:
            - execute(**kwargs)
    """

    @abstractmethod
    async def query(self, **kwargs) -> Any:
        """Execute the query and return the result.

        Args:
            **kwargs: Tool input parameters.

        Returns:
            Structured result for the agent.
        """
        raise NotImplementedError

    async def execute(self, **kwargs) -> Any:
        """Execute the query. Delegates to query()."""
        return await self.query(**kwargs)
