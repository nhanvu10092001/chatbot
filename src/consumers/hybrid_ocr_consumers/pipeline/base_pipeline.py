"""
Base Pipeline class for chaining processing steps
"""
import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional

import numpy as np

logger = logging.getLogger(__name__)


class PipelineStep:
    """Wrapper for a single pipeline step"""

    def __init__(
        self,
        name: str,
        process_func: Callable,
        required_inputs: List[str] = None,
        output_keys: List[str] = None
    ):
        self.name = name
        self.process_func = process_func
        self.required_inputs = required_inputs or []
        self.output_keys = output_keys or []

    def run(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the step with given context"""
        # Extract required inputs from context
        inputs = {key: context[key] for key in self.required_inputs if key in context}
        return self.process_func(**inputs)


class BasePipeline(ABC):
    """Abstract base class for pipelines"""

    def __init__(self, name: str = "pipeline", debug: bool = False):
        self.name = name
        self.debug = debug
        self.steps: List[PipelineStep] = []
        self.context: Dict[str, Any] = {}
        self.timing: Dict[str, float] = {}

    def add_step(
        self,
        name: str,
        process_func: Callable,
        required_inputs: List[str] = None,
        output_keys: List[str] = None
    ) -> "BasePipeline":
        """
        Add a processing step to the pipeline

        Args:
            name: Step name for logging and debugging
            process_func: Function to execute
            required_inputs: Keys required from context
            output_keys: Keys this step will output

        Returns:
            self for chaining
        """
        step = PipelineStep(name, process_func, required_inputs, output_keys)
        self.steps.append(step)
        return self

    def run(self, image: np.ndarray, **kwargs) -> Dict[str, Any]:
        """
        Run the full pipeline

        Args:
            image: Input image
            **kwargs: Additional context values

        Returns:
            Final pipeline results
        """
        # Initialize context
        self.context = {"image": image, **kwargs}
        self.timing = {}
        total_start = time.time()

        logger.info(f"[{self.name}] Starting pipeline with {len(self.steps)} steps")

        for i, step in enumerate(self.steps):
            step_start = time.time()
            logger.info(f"[{self.name}] Step {i+1}/{len(self.steps)}: {step.name}")

            try:
                result = step.run(self.context)

                # Merge result into context
                if isinstance(result, dict):
                    self.context.update(result)

                step_time = time.time() - step_start
                self.timing[step.name] = step_time
                logger.info(f"[{self.name}] {step.name} completed in {step_time:.2f}s")

            except Exception as e:
                logger.error(f"[{self.name}] {step.name} failed: {e}")
                raise

        total_time = time.time() - total_start
        self.timing["total"] = total_time
        logger.info(f"[{self.name}] Pipeline completed in {total_time:.2f}s")

        return self._build_output()

    @abstractmethod
    def _build_output(self) -> Dict[str, Any]:
        """Build the final output from context"""
        raise NotImplementedError

    def get_context(self) -> Dict[str, Any]:
        """Get full pipeline context (for debugging)"""
        return self.context

    def get_timing(self) -> Dict[str, float]:
        """Get timing info for each step"""
        return self.timing
