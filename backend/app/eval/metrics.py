"""Deterministic checks (no LLM): pure functions, testable in isolation."""

import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation

from app.eval.dataset import ExpectedSource

# Brazilian format: "." groups thousands, "," is the decimal mark ("1.522,4", "-21,05").
_NUMBER = re.compile(r"(?<![\w.,])-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|(?<![\w.,])-?\d+(?:,\d+)?")


def parse_number(text: str) -> Decimal:
    return Decimal(text.replace(".", "").replace(",", "."))


def _decimals(value: Decimal) -> int:
    return max(0, -value.as_tuple().exponent)


def numbers_in(text: str) -> list[Decimal]:
    found = []
    for match in _NUMBER.findall(text):
        try:
            found.append(parse_number(match))
        except InvalidOperation:
            continue
    return found


def number_present(expected: str, answer: str) -> bool:
    """The expected number appears in the answer, at the precision the answer used.

    "15,6" matches an expected "15,56" (same value at 1 decimal place), but
    "110,60" doesn't match "110,13" (a different number at 2 places: a flat
    percentage tolerance would accept it). An integer in the answer never matches
    an expected decimal, or the "4" of "4T25" would match "4,35".
    """
    target = parse_number(expected)
    for number in numbers_in(answer):
        places = min(_decimals(target), _decimals(number))
        if _decimals(target) > 0 and _decimals(number) == 0:
            continue
        step = Decimal(1).scaleb(-places)
        if target.quantize(step) == number.quantize(step):
            return True
    return False


def hits_source(source_id: str, page_start: int, page_end: int, expected: ExpectedSource) -> bool:
    return source_id == expected.source_id and any(
        page_start <= p <= page_end for p in expected.pages
    )


def first_hit_rank(
    results: Iterable[tuple[str, int, int]], expected: list[ExpectedSource]
) -> int | None:
    """1-based rank of the first result (source_id, page_start, page_end) that
    contains an expected answer, or None."""
    for rank, (source_id, start, end) in enumerate(results, start=1):
        if any(hits_source(source_id, start, end, e) for e in expected):
            return rank
    return None


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None
