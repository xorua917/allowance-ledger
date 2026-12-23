from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date as Day
import re
from typing import Literal, TypedDict
from uuid import uuid4


EntryType = Literal["income", "expense"]


class LedgerError(ValueError):
    """An error that can be shown with a corrective action."""

    def __init__(self, message: str, hint: str):
        super().__init__(message)
        self.hint = hint


def parse_day(value: str) -> Day:
    value = value.strip()
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return Day.fromisoformat(value)
    except ValueError:
        pass
    raise LedgerError("날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2026-01-15")


def parse_month(value: str) -> str:
    value = value.strip()
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
            Day.fromisoformat(value + "-01")
            return value
    except ValueError:
        pass
    raise LedgerError("월 형식이 올바르지 않습니다 (YYYY-MM).", "예: 2026-01")


def positive_integer(value: str | int, label: str) -> int:
    try:
        if type(value) is int and value > 0:
            return value
        if isinstance(value, str) and re.fullmatch(r"[0-9]+", value.strip()):
            number = int(value.strip())
            if number > 0:
                return number
    except ValueError:
        pass
    raise LedgerError(f"{label}은(는) 양수 정수여야 합니다.", "쉼표와 소수점 없이 숫자를 입력하세요.")


def parse_type(value: str) -> EntryType:
    value = value.strip().lower()
    if value == "income":
        return "income"
    if value == "expense":
        return "expense"
    raise LedgerError("거래 타입을 확인하세요.", "수입은 income, 지출은 expense를 입력하세요.")


def category_name(value: str) -> str:
    name = value.strip()
    if not name or not all(character.isprintable() for character in name):
        raise LedgerError("카테고리 이름이 올바르지 않습니다.", "예: food 또는 교통비")
    return name


def parse_tags(value: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))


def read_tags(record: dict) -> tuple[str, ...]:
    tags = record.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        raise ValueError("tags 배열에 문자열이 필요합니다.")
    return tuple(tags)


def transaction_id() -> str:
    return f"TX-{uuid4().hex}"


@dataclass(frozen=True, slots=True)
class DateRange:
    start: Day | None = None
    end: Day | None = None

    def __post_init__(self) -> None:
        if self.start is not None and self.end is not None and self.start > self.end:
            raise LedgerError("시작일이 종료일보다 늦습니다.", "-from에는 더 이른 날짜를 지정하세요.")

    @classmethod
    def month(cls, value: str) -> DateRange:
        start = Day.fromisoformat(parse_month(value) + "-01")
        end = start.replace(day=monthrange(start.year, start.month)[1])
        return cls(start, end)


ALL_DATES = DateRange()


@dataclass(frozen=True, slots=True)
class Transaction:
    id: str
    date: Day
    type: EntryType
    amount: int
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()

    @classmethod
    def from_record(cls, record: dict) -> Transaction:
        identifier = record["id"]
        memo = record.get("memo", "")
        if not isinstance(identifier, str) or not identifier.strip() or not isinstance(memo, str):
            raise ValueError("문자열 ID와 메모가 필요합니다.")
        if type(record["amount"]) is not int:
            raise ValueError("JSONL 금액은 정수여야 합니다.")
        return cls(identifier, parse_day(record["date"]), parse_type(record["type"]),
                   positive_integer(record["amount"], "금액"), category_name(record["category"]),
                   memo, read_tags(record))

    def to_record(self) -> dict:
        return {
            "id": self.id, "date": self.date.isoformat(), "type": self.type,
            "amount": self.amount, "category": self.category, "memo": self.memo, "tags": list(self.tags),
        }


class TransactionPatch(TypedDict, total=False):
    date: Day
    type: EntryType
    amount: int
    category: str
    memo: str
    tags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RecurringRule:
    id: str
    day: int
    type: EntryType
    amount: int
    category: str
    memo: str
    tags: tuple[str, ...]

    @classmethod
    def from_record(cls, record: dict) -> RecurringRule:
        day = positive_integer(record["day"], "반복일")
        if day > 31 or not isinstance(record["id"], str) or not isinstance(record["memo"], str):
            raise ValueError("반복 규칙에는 1~31의 일자와 ID, 메모가 필요합니다.")
        return cls(record["id"], day, parse_type(record["type"]), positive_integer(record["amount"], "금액"),
                   category_name(record["category"]), record["memo"], read_tags(record))

    def to_record(self) -> dict:
        return {
            "id": self.id, "day": self.day, "type": self.type, "amount": self.amount,
            "category": self.category, "memo": self.memo, "tags": list(self.tags),
        }
