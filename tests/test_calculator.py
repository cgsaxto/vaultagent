"""Unit tests for the calculator tool.

Three categories of tests:
  1. Correct math — verify the walker gets right answers.
  2. Edge cases — division by zero, negative numbers, etc.
  3. Security — malicious inputs must raise ValueError, not silently
     return 0 or some other value.

The security category is the most important: each test here is a regression
guard against a real attack class.
"""
from __future__ import annotations

import pytest

from vaultagent.tools.calculator import _calculator


# ---------- Category 1: Correct math ----------

class TestCorrectMath:
    def test_simple_addition(self):
        assert _calculator("2 + 2") == "4"

    def test_subtraction_order_matters(self):
        assert _calculator("5 - 3") == "2"
        # ↑ This catches the bug where Sub was written as right - left.

    def test_parentheses(self):
        assert _calculator("(1 + 2) * 3") == "9"

    def test_exponent(self):
        assert _calculator("2 ** 10") == "1024"

    def test_modulo(self):
        assert _calculator("10 % 3") == "1"

    def test_unary_minus(self):
        assert _calculator("-5") == "-5"


# ---------- Category 2: Edge cases ----------

class TestEdgeCases:
    def test_division_by_zero_raises(self):
        with pytest.raises(ValueError, match="Division by zero"):
            _calculator("10 / 0")

    def test_modulo_by_zero_raises(self):
        with pytest.raises(ValueError, match="Modulo by zero"):
            _calculator("10 % 0")

    def test_invalid_syntax_raises(self):
        with pytest.raises(ValueError, match="Invalid expression syntax"):
            _calculator("2 + + +")


# ---------- Category 3: Security ----------

class TestSecurity:
    def test_function_call_rejected(self):
        with pytest.raises(ValueError, match="Function calls are not allowed"):
            _calculator("__import__('os').system('ls')")

    def test_name_reference_rejected(self):
        with pytest.raises(ValueError, match="Names are not allowed"):
            _calculator("x")

    def test_boolean_rejected(self):
        with pytest.raises(ValueError, match="Boolean not allowed"):
            _calculator("True + 1")
        # ↑ This catches the bool-is-subclass-of-int trap.

    def test_string_constant_rejected(self):
        with pytest.raises(ValueError, match="Only numeric constants allowed"):
            _calculator("'hello'")
