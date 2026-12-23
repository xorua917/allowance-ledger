from __future__ import annotations

from collections import Counter
from collections.abc import Generator, Iterator
from contextlib import closing
from dataclasses import dataclass, replace
from heapq import merge
from itertools import islice
from operator import attrgetter
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from .csv_io import export_csv, import_csv
from .models import ALL_DATES, DateRange, EntryType, LedgerError, RecurringRule, Transaction, TransactionPatch
from .storage import LedgerStore


@dataclass(frozen=True, slots=True)
class Summary:
    count: int
    income: int
    expense: int
    top: list[tuple[str, int]]
    budget: int | None


def missing_transaction(identifier: str) -> LedgerError:
    return LedgerError(f"거래 ID를 찾을 수 없습니다: {identifier}", "list 또는 search에서 거래 ID 전체를 확인하세요.")


def matches_text(entry: Transaction, query: str, tag: str) -> bool:
    """Compare a memo substring and an exact tag with pre-folded search terms."""
    if query and query not in entry.memo.casefold():
        return False
    return not tag or any(value.casefold() == tag for value in entry.tags)


class BudgetService:
    """Apply category, transaction, and budget rules using a LedgerStore.

    The service accepts typed values and returns records or summaries. The CLI
    handles terminal input and output, and the store handles JSONL and locks.
    """

    def __init__(self, store: LedgerStore):
        self.store = store

    def require_category(self, name: str) -> None:
        if name not in self.store.categories():
            raise LedgerError(f"미등록 카테고리입니다: {name}", "category list로 확인하거나 category add로 등록하세요.")

    def add(self, entry: Transaction) -> None:
        def existing(entries: Iterator[Transaction]) -> Iterator[Transaction]:
            for item in entries:
                if item.id == entry.id:
                    raise LedgerError("거래 ID가 중복됐습니다.", "add 명령을 다시 실행하세요.")
                yield item

        with self.store.session(), closing(self.store.transactions()) as entries:
            self.require_category(entry.category)
            self.store.write_transactions(merge([entry], existing(entries), key=attrgetter("date"), reverse=True))

    def entries(self, *, period: DateRange = ALL_DATES, category: str | None = None, kind: EntryType | None = None,
                keyword: str | None = None, tag: str | None = None, limit: int | None = None,
                ) -> Generator[Transaction, None, None]:
        normalized_query = (keyword or "").casefold()
        normalized_tag = (tag or "").casefold()
        with self.store.session(), closing(self.store.transactions(period)) as entries:
            matches = (
                item for item in entries
                if (category is None or item.category == category)
                and (kind is None or item.type == kind)
                and matches_text(item, normalized_query, normalized_tag)
            )
            yield from islice(matches, limit)

    def apply_patch(self, entry: Transaction, changes: TransactionPatch) -> Transaction:
        updated = replace(entry, **changes)
        self.require_category(updated.category)
        # Validate the one changed record before publishing, even for non-CLI callers.
        return Transaction.from_record(updated.to_record())

    def changed_rows(self, entries: Iterator[Transaction], identifier: str,
                     changes: TransactionPatch | None) -> Iterator[Transaction]:
        """Patch in place or omit the target. Exhaustion validates uniqueness before publication."""
        found = False
        for entry in entries:
            if entry.id != identifier:
                yield entry
                continue
            if found:
                raise LedgerError(f"저장 파일에 중복 ID가 있습니다: {identifier}", "원본을 보존한 뒤 중복을 확인하세요.")
            found = True
            if changes is not None:
                yield self.apply_patch(entry, changes)
        if not found:
            raise missing_transaction(identifier)

    def rewrite(self, identifier: str, changes: TransactionPatch | None, *, moved: Transaction | None = None) -> None:
        # Own the file reader here. A failed writer can leave merge suspended in a traceback.
        with closing(self.store.transactions()) as entries:
            remaining = self.changed_rows(entries, identifier, changes)
            if moved is not None:
                remaining = merge([moved], remaining, key=attrgetter("date"), reverse=True)
            self.store.write_transactions(remaining)

    def update(self, identifier: str, changes: TransactionPatch) -> None:
        if not changes or changes.keys() - TransactionPatch.__annotations__.keys():
            raise LedgerError("수정할 필드가 올바르지 않습니다.", "update -help에서 수정 가능한 옵션을 확인하세요.")
        with self.store.session():
            # A non-date edit keeps its position, so no separate ID lookup is necessary.
            if "date" in changes:
                with closing(self.store.transactions()) as entries:
                    current = next((entry for entry in entries if entry.id == identifier), None)
                if current is None:
                    raise missing_transaction(identifier)
                if current.date != changes["date"]:
                    updated = self.apply_patch(current, changes)
                    self.rewrite(identifier, None, moved=updated)
                    return
            self.rewrite(identifier, changes)

    def delete(self, identifier: str) -> None:
        with self.store.session():
            self.rewrite(identifier, None)

    def categories(self) -> list[str]:
        with self.store.session():
            return sorted(self.store.categories())

    def add_category(self, name: str) -> None:
        with self.store.session():
            categories = self.store.categories()
            if name in categories:
                raise LedgerError(f"이미 등록된 카테고리입니다: {name}", "category list에서 목록을 확인하세요.")
            self.store.write_categories(categories | {name})

    def remove_category(self, name: str) -> None:
        with self.store.session():
            categories = self.store.categories()
            if name not in categories:
                raise LedgerError(f"등록되지 않은 카테고리입니다: {name}", "category list에서 이름을 확인하세요.")
            with closing(self.store.transactions()) as entries:
                if any(entry.category == name for entry in entries):
                    raise LedgerError(f"사용 중인 카테고리입니다: {name}", "해당 거래의 카테고리를 먼저 변경하거나 거래를 삭제하세요.")
            with closing(self.store.rules()) as rules:
                if any(rule.category == name for rule in rules):
                    raise LedgerError(f"반복 규칙이 사용 중인 카테고리입니다: {name}", "recurring list에서 적용 규칙을 확인하세요.")
            self.store.write_categories(categories - {name})

    def set_budget(self, month: str, amount: int) -> None:
        with self.store.session():
            values = self.store.budgets()
            values[month] = amount
            self.store.write_budgets(values)

    def budgets(self) -> dict[str, int]:
        with self.store.session():
            return self.store.budgets()

    def summary(self, month: str, top: int) -> Summary:
        income = expense = count = 0
        spending: Counter[str] = Counter()
        with self.store.session():
            for entry in self.store.transactions(DateRange.month(month)):
                count += 1
                if entry.type == "income":
                    income += entry.amount
                else:
                    expense += entry.amount
                    spending[entry.category] += entry.amount
            budget = self.store.budgets().get(month)
        ranked = sorted(spending.items(), key=lambda item: (-item[1], item[0]))
        return Summary(count, income, expense, ranked[:top], budget)

    def import_file(self, source: Path) -> tuple[int, int]:
        return import_csv(self.store, source)

    def export_file(self, target: Path, period: DateRange) -> int:
        return export_csv(self.store, target, period)

    def backup(self) -> Path:
        with self.store.session():
            return self.store.backup()

    def add_rule(self, rule: RecurringRule) -> None:
        with self.store.session():
            self.require_category(rule.category)
            self.store.write_rules([*self.store.rules(), rule])

    def rules(self) -> list[RecurringRule]:
        with self.store.session():
            return list(self.store.rules())

    def generate(self, month: str) -> tuple[int, int]:
        period = DateRange.month(month)
        assert period.start is not None and period.end is not None
        with self.store.session():
            categories = self.store.categories()
            pending = {}
            for rule in self.store.rules():
                if rule.category not in categories:
                    raise LedgerError(f"반복 규칙의 카테고리가 없습니다: {rule.category}", "category add로 카테고리를 복원하세요.")
                identifier = f"TX-{uuid5(NAMESPACE_URL, f'budget-app/recurring/{rule.id}/{month}').hex}"
                day = period.start.replace(day=min(rule.day, period.end.day))
                pending[identifier] = Transaction(identifier, day, rule.type, rule.amount, rule.category, rule.memo, rule.tags)
            total = len(pending)
            # An edit may have moved a generated transaction outside its original month.
            if pending:
                with closing(self.store.transactions()) as entries:
                    for entry in entries:
                        pending.pop(entry.id, None)
                        if not pending:
                            break
            if pending:
                self.store.add_sorted(sorted(pending.values(), key=attrgetter("date"), reverse=True))
            return len(pending), total - len(pending)
