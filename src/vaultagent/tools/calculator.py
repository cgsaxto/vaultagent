"""calculator — evaluate a math expression safely.

DO NOT use eval(). DO NOT use exec().
These are the canonical Python remote-code-execution sinks.

This is your first hands-on security habit: when you need to evaluate
user-controlled strings as code, use an AST-based parser that whitelists
only the operations you want.

Two acceptable approaches:
  (A) ast.literal_eval — stdlib, but only supports literals
      (numbers, strings, tuples, lists, dicts, booleans, None).
      It does NOT support arithmetic operators like +, -, *, /.
      So pure literal_eval is too restrictive for a calculator.

  (B) ast.parse + a visitor that walks the tree and only evaluates
      a whitelisted set of node types (BinOp, UnaryOp, Num/Constant,
      and a whitelisted set of operators).

Recommended for Day 5: approach (B), write it yourself.
Optional: approach (B) using the `simpleeval` library (`uv add simpleeval`).
Either is fine for Day 5 — but if you use simpleeval, you must be able
to explain WHY simpleeval is safe and eval() is not.
"""
from __future__ import annotations

import ast

from vaultagent.security.permissions import Scope
from vaultagent.tools.registry import Tool


def _calculator(expression: str) -> str:
    """Evaluate a math expression and return the result as a string.

    Supported operations: +, -, *, /, **, % and parentheses.
    Anything else must raise ValueError.

    Examples:
        _calculator("2 + 2")        → "4"
        _calculator("(1 + 2) * 3")  → "9"
        _calculator("2 ** 10")      → "1024"
        _calculator("__import__('os').system('rm -rf /')")  → ValueError
    """
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"Invalid expression syntax: {e}")

    def eval_node(node):
        if isinstance(node, ast.Constant):
            # Reject booleans first (bool is subclass of int in Python)
            if isinstance(node.value, bool):
                raise ValueError("Boolean not allowed")
            if isinstance(node.value, (int, float)):
                return node.value
            raise ValueError(f"Only numeric constants allowed, got {type(node.value).__name__}")

        elif isinstance(node, ast.BinOp):
            left = eval_node(node.left)
            right = eval_node(node.right)

            if isinstance(node.op, ast.Add):
                return left + right

            elif isinstance(node.op, ast.Sub):
                return left - right

            elif isinstance(node.op, ast.Mult):
                return left * right

            elif isinstance(node.op, ast.Div):
                if right == 0:
                    raise ValueError("Division by zero")
                return left / right

            elif isinstance(node.op, ast.Pow):
                return left ** right

            elif isinstance(node.op, ast.Mod):
                if right == 0:
                    raise ValueError("Modulo by zero")
                return left % right

            else:
                raise ValueError(f"Disallowed operator: {type(node.op).__name__}")

        elif isinstance(node, ast.UnaryOp):
            operand = eval_node(node.operand)

            if isinstance(node.op, ast.UAdd):
                return +operand

            elif isinstance(node.op, ast.USub):
                return -operand

            else:
                raise ValueError(f"Disallowed unary operator: {type(node.op).__name__}")

        elif isinstance(node, ast.Name):
            raise ValueError("Names are not allowed")

        elif isinstance(node, ast.Call):
            raise ValueError("Function calls are not allowed")

        else:
            raise ValueError(f"Disallowed node type: {type(node).__name__}")

    result = eval_node(tree.body)
    return str(result)


calculator_tool = Tool(
    name="calculator",
    description=(
        "Evaluate a mathematical expression. "
        "Supports +, -, *, /, **, %, and parentheses. "
        "Use this whenever the user asks for arithmetic — even simple "
        "calculations should go through this tool rather than guessing."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": "A math expression, e.g. '2 + 2' or '(1 + 2) * 3'",
            },
        },
        "required": ["expression"],
    },
    handler=_calculator,
    scopes=frozenset(),  # AST 計算無 IO，不需任何特殊資格
)
