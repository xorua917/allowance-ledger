from __future__ import annotations

from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from heapq import merge
import json
import os
import sys
from operator import attrgetter
from pathlib import Path
from tempfile import mkstemp
from time import monotonic, sleep
from typing import TypeVar
from zipfile import ZIP_DEFLATED, ZipFile

from .models import ALL_DATES, DateRange, LedgerError, RecurringRule, Transaction, category_name, parse_month, positive_integer


LOCK_TIMEOUT = 5.0
LOCK_RETRY = 0.05
Record = TypeVar("Record")
DEFAULT_CATEGORIES = ("food", "transport", "rent", "salary", "other")


class ReplacementError(OSError):
    """The OS reported an error at the publication boundary."""


@contextmanager
def atomic_target(target: Path, *, overwrite: bool = True) -> Iterator[Path]:
    """Write into the same directory and publish after the writer succeeds."""
    descriptor, name = mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    temporary = Path(name)
    moved = False
    try:
        os.close(descriptor)
        yield temporary
        with temporary.open("rb+") as stream:
            os.fsync(stream.fileno())
        if overwrite:
            try:
                os.replace(temporary, target)
                moved = True
            except OSError as exc:
                raise ReplacementError(f"{target.name} 교체 실패 ({exc})") from exc
        elif os.name == "nt":
            os.rename(temporary, target)
            moved = True
        else:
            os.link(temporary, target)
    finally:
        if not moved:
            temporary.unlink(missing_ok=True)


@contextmanager
def lock_file(path: Path) -> Iterator[None]:
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        if sys.platform == "win32":
            import msvcrt

            def acquire() -> None:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            def acquire() -> None:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)

        deadline = monotonic() + LOCK_TIMEOUT
        while True:
            try:
                acquire()
                break
            except OSError as exc:
                if monotonic() >= deadline:
                    raise LedgerError("다른 프로세스가 가계부를 사용 중입니다.", "현재 명령이 끝난 뒤 다시 실행하세요.") from exc
                sleep(LOCK_RETRY)
        yield


def write_rows(path: Path, rows: Iterable[dict]) -> None:
    with atomic_target(path) as temporary, temporary.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_rows(path: Path, decode: Callable[[dict], Record]) -> Generator[Record, None, None]:
    # Decode one physical line at a time, even when a later line is not UTF-8.
    with path.open("rb") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line.decode("utf-8"))
                if not isinstance(record, dict):
                    raise ValueError("JSON 객체가 필요합니다.")
                value = decode(record)
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                raise LedgerError(f"{path.name} {line_number}행을 읽을 수 없습니다: {exc}",
                                  "파일을 수정하기 전에 원본을 보존하고 JSONL 형식을 확인하세요.") from exc
            yield value


def read_budget(record: dict) -> tuple[str, int]:
    return parse_month(record["month"]), positive_integer(record["amount"], "예산")


class LedgerStore:
    """Own JSONL persistence, the process lock, and atomic file replacement.

    Readers receive a validated, newest-first stream. BudgetService supplies
    the business rules that decide which transactions and categories change.
    """

    def __init__(self, directory: Path):
        self.directory = directory
        self.transaction_path = directory / "transactions.jsonl"
        self.category_path = directory / "categories.jsonl"
        self.budget_path = directory / "budgets.jsonl"
        self.recurring_path = directory / "recurring.jsonl"

    @contextmanager
    def session(self) -> Iterator[None]:
        self.directory.mkdir(parents=True, exist_ok=True)
        with lock_file(self.directory / ".ledger.lock"):
            for path in (self.transaction_path, self.budget_path, self.recurring_path):
                if not path.exists():
                    write_rows(path, ())
            if not self.category_path.exists():
                self.write_categories(DEFAULT_CATEGORIES)
            yield

    def transactions(self, period: DateRange = ALL_DATES) -> Generator[Transaction, None, None]:
        previous = None
        with closing(read_rows(self.transaction_path, Transaction.from_record)) as rows:
            for entry in rows:
                if previous is not None and entry.date > previous:
                    raise LedgerError("거래 파일의 날짜가 최신순으로 정렬되어 있지 않습니다.",
                                      "기존 파일은 보존하세요. 정렬된 백업을 사용하거나 CSV로 다시 가져오세요.")
                previous = entry.date
                if period.end is not None and entry.date > period.end:
                    continue
                if period.start is not None and entry.date < period.start:
                    break
                yield entry

    def write_transactions(self, entries: Iterable[Transaction]) -> None:
        write_rows(self.transaction_path, (entry.to_record() for entry in entries))

    def add_sorted(self, entries: Iterable[Transaction]) -> None:
        with closing(self.transactions()) as existing:
            self.write_transactions(merge(entries, existing, key=attrgetter("date"), reverse=True))

    def categories(self) -> set[str]:
        return set(read_rows(self.category_path, lambda record: category_name(record["name"])))

    def write_categories(self, categories: Iterable[str]) -> None:
        write_rows(self.category_path, ({"name": name} for name in sorted(categories)))

    def budgets(self) -> dict[str, int]:
        return dict(read_rows(self.budget_path, read_budget))

    def write_budgets(self, budgets: dict[str, int]) -> None:
        write_rows(self.budget_path, ({"month": month, "amount": amount} for month, amount in sorted(budgets.items())))

    def rules(self) -> Generator[RecurringRule, None, None]:
        return read_rows(self.recurring_path, RecurringRule.from_record)

    def write_rules(self, rules: Iterable[RecurringRule]) -> None:
        write_rows(self.recurring_path, (rule.to_record() for rule in rules))

    def backup(self) -> Path:
        directory = self.directory / "backups"
        directory.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        target = directory / f"allowance-{stamp}.zip"
        paths = (self.transaction_path, self.category_path, self.budget_path, self.recurring_path)
        with atomic_target(target, overwrite=False) as temporary, ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            for path in paths:
                archive.write(path, arcname=path.name)
        return target
