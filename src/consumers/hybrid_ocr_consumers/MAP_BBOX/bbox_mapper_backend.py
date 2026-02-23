
from abc import ABC, abstractmethod
from typing import Any, Dict

class BBoxMapperBackend(ABC):
    def __init__(
        self,
        config: Dict[str, Any],
        name: str = "base",
        initialized: bool = False
    ):
        self.config = config
        self.name = name
        self.initialized = initialized

    @abstractmethod
    def initialize(self) -> None:
        raise NotImplementedError("Subclass must implement initialize()")
