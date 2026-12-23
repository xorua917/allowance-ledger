from __future__ import annotations

from collections.abc import Generator, Iterable, Iterator
from itertools import chain
import re
import unicodedata

from .models import Transaction
from .service import Summary


JOINER = "\u200d"


def character_width(character: str) -> int:
    return 2 if unicodedata.east_asian_width(character) in ("W", "F") else 1


def cell_width(value: str) -> int:
    """Standard tables and compact cards share the same display units."""
    return display_width(value)


def printable(value: str) -> str:
    return "".join(character if character == JOINER or character.isprintable() else " " for character in value)


def align_cell(value: str, width: int) -> str:
    value = printable(value)
    if cell_width(value) > width:
        parts = []
        remaining = width - 1
        for unit, cells in display_units(value):
            if cells > remaining:
                break
            parts.append(unit)
            remaining -= cells
        value = "".join(parts) + "…"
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
        yield f"예산: {summary.budget:,}원 (사용률 {budget_usage(summary.expense, summary.budget)})"
        if summary.expense > summary.budget:
            yield f"[경고] 월 예산을 {summary.expense - summary.budget:,}원 초과했습니다."
    if summary.top:
        yield "지출 TOP"
        for rank, (category, amount) in enumerate(summary.top, 1):
            yield f"{rank}) {category} {amount:,}원"


def budget_usage(expense: int, budget: int) -> str:
    tenths = (expense * 1000 + budget // 2) // budget
    whole, fraction = divmod(tenths, 10)
    return f"{whole}.{fraction}%"


def regional_indicator(character: str) -> bool:
    return "\U0001f1e6" <= character <= "\U0001f1ff"


def joins_hangul(previous: str, character: str) -> bool:
    if "\u1161" <= character <= "\u1175":
        return "\u1100" <= previous <= "\u1112"
    if "\u11a8" <= character <= "\u11c2":
        return ("\u1161" <= previous <= "\u1175"
                or ("\uac00" <= previous <= "\ud7a3" and (ord(previous) - 0xAC00) % 28 == 0))
    return False


def joins_unit(unit: list[str], character: str) -> bool:
    if character == JOINER or unit[-1] == JOINER:
        return True
    if unicodedata.category(character).startswith("M") or "\U0001f3fb" <= character <= "\U0001f3ff":
        return True
    if len(unit) == 1 and regional_indicator(unit[0]) and regional_indicator(character):
        return True
    return joins_hangul(unit[-1], character)


def unit_width(unit: list[str]) -> int:
    if len(unit) == 2 and all(regional_indicator(ch) for ch in unit):
        return 2
    if "\ufe0f" in unit or "\u20e3" in unit:
        return 2
    return max((character_width(ch) for ch in unit
                if ch != JOINER and not unicodedata.category(ch).startswith("M")), default=0)


def display_units(value: str) -> Iterator[tuple[str, int]]:
    """Keep common combining, Hangul jamo, and emoji sequences together."""
    unit: list[str] = []
    for character in value:
        if unit and not joins_unit(unit, character):
            yield "".join(unit), unit_width(unit)
            unit.clear()
        unit.append(character)
    if unit:
        yield "".join(unit), unit_width(unit)


def display_width(value: str) -> int:
    return sum(cells for _, cells in display_units(value))


def wrap_cells(value: str, width: int) -> Iterator[str]:
    """Prefer word boundaries, splitting overlong words between display units."""
    parts: list[str] = []
    used = 0
    spaces = ""
    for match in re.finditer(r"[^ ]+| +", value):
        word = match[0]
        if word.startswith(" "):
            spaces = word
            continue
        units = tuple(display_units(word))
        if parts and used + len(spaces) + sum(cells for _, cells in units) > width:
            yield "".join(parts)
            parts.clear()
            used = 0
        if parts:
            parts.append(spaces)
            used += len(spaces)
        spaces = ""
        for unit, cells in units:
            if used + cells > width:
                yield "".join(parts)
                parts.clear()
                used = 0
            parts.append(unit)
            used += cells
    if parts:
        yield "".join(parts)


def compact_details(entry: Transaction, sign: str) -> Iterator[str]:
    yield f"{sign}{entry.amount:,}원"
    memo = printable(entry.memo).strip()
    if memo:
        yield f"메모  {memo}"
    if entry.tags:
        tags = " ".join(f"#{printable(tag)}" for tag in entry.tags)
        yield f"태그  {tags}"


def compact_entry_lines(entries: Iterable[Transaction], columns: int) -> Generator[str, None, None]:
    width = min(68, max(6, columns))
    rows = iter(entries)
    first = next(rows, None)
    if first is None:
        yield from wrap_cells("거래 내역이 없습니다.", width)
        return

    yield from wrap_cells("거래 내역 · 최신순", width)
    yield "─" * width
    for rank, entry in enumerate(chain((first,), rows), 1):
        if rank > 1:
            yield ""
        kind, sign = ("수입", "+") if entry.type == "income" else ("지출", "-")
        category = printable(entry.category)
        yield from wrap_cells(f"{rank:02d}  {entry.date}  {kind} · {category}", width)
        for detail in compact_details(entry, sign):
            for line in wrap_cells(detail, width - 4):
                yield f"    {line}"

        identifier = printable(entry.id)
        prefix = "    ID  "
        if len(prefix) + display_width(identifier) <= width:
            yield prefix + identifier
        else:
            yield "    ID"
            yield identifier


def amount_row(label: str, value: str, width: int) -> Iterator[str]:
    gap = width - display_width(label) - display_width(value)
    if gap >= 2:
        yield label + " " * gap + value
    else:
        yield from wrap_cells(label, width)
        yield from wrap_cells(value, width)


def compact_summary_lines(month: str, summary: Summary, columns: int) -> Iterator[str]:
    width = min(44, max(6, columns))
    rule = "─" * width
    yield from wrap_cells(f'{month.replace("-", ".")}  /  MONTHLY LEDGER', width)
    yield rule
    if summary.count == 0:
        yield from wrap_cells("데이터 없음", width)
        yield ""
    income = f"+{summary.income:,}원" if summary.income else "0원"
    expense = f"-{summary.expense:,}원" if summary.expense else "0원"
    yield from amount_row("수입", income, width)
    yield from amount_row("지출", expense, width)
    yield from amount_row("잔액", f"{summary.income - summary.expense:,}원", width)
    yield ""
    if summary.budget is None:
        yield from amount_row("월 예산", "미설정", width)
    else:
        yield from amount_row("월 예산", f"{summary.budget:,}원", width)
        yield from amount_row("사용 금액", f"{summary.expense:,}원", width)
        yield from amount_row("사용률", budget_usage(summary.expense, summary.budget), width)
        if summary.expense > summary.budget:
            yield ""
            yield from wrap_cells(f"[경고] 월 예산 {summary.expense - summary.budget:,}원 초과", width)
    if summary.top:
        yield ""
        yield from wrap_cells("지출 상위 카테고리", width)
        for rank, (category, amount) in enumerate(summary.top, 1):
            yield from amount_row(f"{rank:02d}  {printable(category)}", f"{amount:,}원", width)
    yield rule
