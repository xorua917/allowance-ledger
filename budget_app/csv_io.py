from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing
import csv
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5

from .models import DateRange, LedgerError, Transaction, category_name, parse_day, parse_tags, parse_type, positive_integer
from .storage import LedgerStore, atomic_target


COLUMNS = ("date", "type", "category", "amount", "memo", "tags")
REQUIRED_COLUMNS = set(COLUMNS[:4])


def export_csv(store: LedgerStore, target: Path, period: DateRange) -> int:
    count = 0
    target = target.absolute()
    if target.exists() or target.is_symlink():
        raise LedgerError(f"이미 있는 파일입니다: {target}", "기존 파일을 보존할 수 있도록 새 파일명을 지정하세요.")
    with store.session():
        try:
            with atomic_target(target, overwrite=False) as temporary, temporary.open(
                "w", encoding="utf-8", newline="",
            ) as stream:
                writer = csv.writer(stream)
                writer.writerow(COLUMNS)
                for entry in store.transactions(period):
                    writer.writerow((entry.date.isoformat(), entry.type, entry.category, entry.amount,
                                     entry.memo, ",".join(entry.tags)))
                    count += 1
        except FileExistsError as exc:
            raise LedgerError(f"이미 있는 파일입니다: {target}", "다른 파일명으로 내보내세요.") from exc
    return count


def snapshot_csv(source: Path, snapshot: Path) -> str:
    digest = sha256()
    with source.open("rb") as original, snapshot.open("wb") as copy:
        for chunk in iter(lambda: original.read(1024 * 1024), b""):
            digest.update(chunk)
            copy.write(chunk)
    return digest.hexdigest()


def csv_rows(snapshot: Path, fingerprint: str, categories: set[str]) -> Iterator[tuple[int, str, str, str]]:
    with snapshot.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if not REQUIRED_COLUMNS.issubset(fields) or len(fields) != len(set(fields)):
            raise LedgerError("CSV 헤더가 올바르지 않습니다.", "date, type, category, amount 열을 한 번씩 넣으세요.")
        for position, row in enumerate(reader, 1):
            try:
                if None in row or any(row[key] is None for key in REQUIRED_COLUMNS):
                    raise LedgerError("열 개수가 헤더와 일치하지 않습니다.", "쉼표가 들어간 값은 큰따옴표로 감싸세요.")
                category = category_name(row["category"])
                if category not in categories:
                    raise LedgerError(f"미등록 카테고리입니다: {category}", "category add로 먼저 등록하세요.")
                identifier = f"TX-{uuid5(NAMESPACE_URL, f'budget-app/import/{fingerprint}/{position}').hex}"
                entry = Transaction(identifier, parse_day(row["date"]), parse_type(row["type"]),
                                    positive_integer(row["amount"], "금액"), category,
                                    row.get("memo") or "", parse_tags(row.get("tags") or ""))
            except LedgerError as exc:
                raise LedgerError(f"CSV {reader.line_num}행: {exc}", exc.hint) from exc
            yield position, entry.id, entry.date.isoformat(), json.dumps(entry.to_record(), ensure_ascii=False)


def import_csv(store: LedgerStore, source: Path) -> tuple[int, int]:
    # SQLite holds and sorts the temporary batch on disk. The ledger itself is JSONL.
    with store.session(), TemporaryDirectory(prefix=".csv-", dir=store.directory) as folder:
        directory = Path(folder)
        snapshot = directory / "input.csv"
        fingerprint = snapshot_csv(source, snapshot)
        with closing(sqlite3.connect(directory / "stage.sqlite")) as stage:
            stage.execute("PRAGMA temp_store = FILE")
            stage.execute("CREATE TABLE incoming (position INTEGER PRIMARY KEY, id TEXT UNIQUE, day TEXT, payload TEXT)")
            inserted = stage.executemany("INSERT INTO incoming VALUES (?, ?, ?, ?)",
                                         csv_rows(snapshot, fingerprint, store.categories())).rowcount
            skipped = stage.executemany("DELETE FROM incoming WHERE id = ?",
                                        ((entry.id,) for entry in store.transactions())).rowcount
            added = inserted - skipped
            if added:
                staged = stage.execute("SELECT payload FROM incoming ORDER BY day DESC, position DESC")
                store.add_sorted(Transaction.from_record(json.loads(payload)) for (payload,) in staged)
            return added, skipped
