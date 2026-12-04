"""Safe arithmetic for the agent: numbers and + - * / ** ( ) only, no eval().

LLMs make arithmetic mistakes; a calculator call is exact and recorded. Parsing
with `ast` and walking only the allowed nodes means no names, calls or
attributes can ever run, whatever text the model sends.
"""

import ast
import math
import operator

_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
MAX_EXPRESSION = 200


class CalculatorError(ValueError):
    pass


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 10:
            raise CalculatorError("exponent too large")
        return _BINARY[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    raise CalculatorError(f"not allowed: {ast.dump(node)[:60]}")


def calculate(expression: str) -> float:
    """Evaluates e.g. "41.81 / 10.8949" or "(15.56 - 32.71) / 32.71 * 100".
    Brazilian decimal commas are accepted ("41,81")."""
    if len(expression) > MAX_EXPRESSION:
        raise CalculatorError("expression too long")
    normalized = expression.replace(",", ".")
    try:
        tree = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        raise CalculatorError(f"invalid expression: {expression!r}") from exc
    try:
        value = _eval(tree.body)
    except ZeroDivisionError as exc:
        raise CalculatorError("division by zero") from exc
    except OverflowError as exc:  # "1e308 ** 2": float pow raises instead of giving inf
        raise CalculatorError("result too large") from exc
    # "1e308 * 10" gives inf and "inf - inf" nan without raising: neither is an answer.
    if not math.isfinite(value):
        raise CalculatorError("result too large")
    return value
