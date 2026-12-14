from __future__ import annotations

from collections.abc import Iterable, Iterator
from itertools import chain
import unicodedata

from .models import Transaction
from .service import Summary


def cell_width(value: str) -> int:
    return sum(2 if unicodedata.east_asian_width(character) in ("W", "F") else 1
               for character in value if not unicodedata.combining(character))


def printable(value: str) -> str:
    return "".join(character if character.isprintable() else " " for character in value)


def align_cell(value: str, width: int) -> str:
    value = printable(value)
    if cell_width(value) > width:
        shortened = ""
        for character in value:
            if cell_width(shortened + character) > width - 1:
                break
            shortened += character
        value = shortened + "…"
    return value + " " * (width - cell_width(value))


def table_lines(entries: Iterable[Transaction]) -> Iterator[str]:
    rows = iter(entries)
    first = next(rows, None)
    if first is None:
        yield "거래 내역이 없습니다."
        return
    heading = " | ".join((align_cell("ID", 35), align_cell("날짜", 10), align_cell("타입", 7),
                          align_cell("카테고리", 14), align_cell("금액(원)", 13), "메모 / 태그"))
    yield heading
    yield "-" * cell_width(heading)
    for entry in chain((first,), rows):
        tags = ", ".join(entry.tags)
        memo = f"{entry.memo} [{tags}]" if tags else entry.memo
        yield " | ".join((align_cell(entry.id, 35), entry.date.isoformat(), align_cell(entry.type, 7),
                          align_cell(entry.category, 14), f"{entry.amount:>13,}", printable(memo)))


def summary_lines(month: str, summary: Summary) -> Iterator[str]:
    yield f"{month} 월별 요약"
    if summary.count == 0:
        yield "데이터 없음"
    yield f"총 수입: {summary.income:,}원"
    yield f"총 지출: {summary.expense:,}원"
    yield f"잔액: {summary.income - summary.expense:,}원"
    if summary.budget is not None:
        tenths = (summary.expense * 1000 + summary.budget // 2) // summary.budget
        whole, fraction = divmod(tenths, 10)
        yield f"예산: {summary.budget:,}원 (사용률 {whole}.{fraction}%)"
        if summary.expense > summary.budget:
            yield f"[경고] 월 예산을 {summary.expense - summary.budget:,}원 초과했습니다."
    if summary.top:
        yield "지출 TOP"
        for rank, (category, amount) in enumerate(summary.top, 1):
            yield f"{rank}) {category} {amount:,}원"
