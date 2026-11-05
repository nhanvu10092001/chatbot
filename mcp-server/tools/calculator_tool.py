"""Safe AST-validated Sandboxed Python Calculator & Evaluator tool."""

import ast
import asyncio
import datetime as dt
import decimal
import fractions
import json
import math
import re
import statistics
from typing import Any, Dict, List

from pydantic import BaseModel, Field


class PythonCalculatorInput(BaseModel):
    """Input schema for executing safe Python math, date arithmetic, or data calculations."""

    expression_or_code: str = Field(
        description=(
            "Mathematical expression or short Python snippet using safe modules (`math`, `statistics`, `datetime`, "
            "`decimal`, `fractions`, `json`, `re`). Assign final result to `result` or provide a single expression."
        )
    )


_FORBIDDEN_AST_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.Global,
    ast.Nonlocal,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.Raise,
    ast.Delete,
)

_SAFE_BUILTINS: Dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bin": bin,
    "bool": bool,
    "chr": chr,
    "dict": dict,
    "divmod": divmod,
    "enumerate": enumerate,
    "filter": filter,
    "float": float,
    "format": format,
    "frozenset": frozenset,
    "hex": hex,
    "int": int,
    "isinstance": isinstance,
    "len": len,
    "list": list,
    "map": map,
    "max": max,
    "min": min,
    "oct": oct,
    "ord": ord,
    "pow": pow,
    "print": print,
    "range": range,
    "reversed": reversed,
    "round": round,
    "set": set,
    "slice": slice,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "True": True,
    "False": False,
    "None": None,
}


def _validate_safe_ast(tree: ast.AST) -> None:
    for node in ast.walk(tree):
        if isinstance(node, _FORBIDDEN_AST_NODES):
            raise ValueError(f"Disallowed syntax in calculator sandbox: {type(node).__name__}")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ValueError("Access to private/dunder attributes is prohibited in sandbox.")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise ValueError("Access to private/dunder identifiers is prohibited in sandbox.")


def python_calculator(expression_or_code: str) -> str:
    """Execute a safe mathematical or Python calculation and return the result."""
    code = (expression_or_code or "").strip()
    if not code:
        return json.dumps({"error": "Empty expression provided."})

    # Strip accidental markdown code fences
    if code.startswith("```"):
        code = re.sub(r"^```(?:python|py)?\s*", "", code)
        code = re.sub(r"\s*```$", "", code).strip()

    try:
        parsed = ast.parse(code, mode="exec")
        _validate_safe_ast(parsed)

        captured_prints: List[str] = []

        def _safe_print(*args: Any, **kwargs: Any) -> None:
            sep = kwargs.get("sep", " ")
            captured_prints.append(sep.join(str(a) for a in args))

        env: Dict[str, Any] = {
            "__builtins__": {**_SAFE_BUILTINS, "print": _safe_print},
            "math": math,
            "statistics": statistics,
            "datetime": dt,
            "dt": dt,
            "Decimal": decimal.Decimal,
            "Fraction": fractions.Fraction,
            "json": json,
            "re": re,
        }
        local_ns: Dict[str, Any] = {}

        # If the last statement is an expression, evaluate and return its value automatically
        if parsed.body and isinstance(parsed.body[-1], ast.Expr):
            last_expr = parsed.body.pop()
            if parsed.body:
                exec(compile(parsed, "<calculator>", "exec"), env, local_ns)
            merged = {**env, **local_ns}
            val = eval(compile(ast.Expression(last_expr.value), "<calculator>", "eval"), merged, local_ns)
        else:
            exec(compile(parsed, "<calculator>", "exec"), env, local_ns)
            val = local_ns.get("result", local_ns.get("ans", local_ns.get("output")))

        return json.dumps(
            {
                "expression": code,
                "result": val if isinstance(val, (int, float, str, bool, list, dict, type(None))) else str(val),
                "printed_output": "\n".join(captured_prints) if captured_prints else None,
            },
            ensure_ascii=False,
            indent=2,
        )
    except Exception as e:
        return json.dumps({"expression": code, "error": f"Calculation error: {str(e)}"}, ensure_ascii=False)


async def python_calculator_async(expression_or_code: str) -> str:
    return await asyncio.to_thread(python_calculator, expression_or_code)
