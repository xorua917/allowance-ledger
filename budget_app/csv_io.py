from __future__ import annotations

from collections.abc import Generator, Iterator
from contextlib import closing
import csv
from hashlib import sha256
import json
import re
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5

from .models import DateRange, LedgerError, Transaction, category_name, parse_day, parse_tags, parse_type, positive_integer
from .storage import LedgerStore, ReplacementError, atomic_target


COLUMNS = ("date", "type", "category", "amount", "memo", "tags")
REQUIRED_COLUMNS = set(COLUMNS[:4])


def export_csv(store: LedgerStore, target: Path, period: DateRange) -> int:
    count = 0
    target = target.absolute()
    if target.exists() or target.is_symlink():
        raise LedgerError(f"이미 있는 파일입니다: {target}", "기존 파일을 보존할 수 있도록 새 파일명을 지정하세요.")
    with store.session(), closing(store.transactions(period)) as entries:
        try:
            with atomic_target(target, overwrite=False) as temporary, temporary.open(
                "w", encoding="utf-8", newline="",
            ) as stream:
                writer = csv.writer(stream)
                writer.writerow(COLUMNS)
                for entry in entries:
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


INVALID_UTF8 = re.compile(r"[\udc80-\udcff]")
StageRow = tuple[int, str, str, str]


def decoded_lines(lines: Iterator[str]) -> Iterator[str]:
    """Locate invalid bytes on the physical line even if TextIO read ahead."""
    for number, line in enumerate(lines, 1):
        if INVALID_UTF8.search(line):
            raise LedgerError(f"CSV {number}행에 잘못된 UTF-8 바이트가 있습니다.", "CSV를 UTF-8로 다시 저장하세요.")
        yield line


def parse_csv_entry(row: dict[str, str], identifier: str, categories: set[str]) -> Transaction:
    category = category_name(row["category"])
    if category not in categories:
        raise LedgerError(f"미등록 카테고리입니다: {category}", "category add로 먼저 등록하세요.")
    return Transaction(identifier, parse_day(row["date"]), parse_type(row["type"]),
                       positive_integer(row["amount"], "금액"), category,
                       row.get("memo", ""), parse_tags(row.get("tags", "")))


def csv_rows(snapshot: Path, fingerprint: str, categories: set[str]) -> Generator[StageRow, None, None]:
    with snapshot.open(encoding="utf-8-sig", errors="surrogateescape", newline="") as stream:
        reader = csv.reader(decoded_lines(stream), strict=True)
        try:
            fields = next(reader, [])
            if not REQUIRED_COLUMNS.issubset(fields) or len(fields) != len(set(fields)):
                raise LedgerError("CSV 헤더(1행)가 올바르지 않습니다.", "date, type, category, amount 열을 한 번씩 넣으세요.")
            position = 0
            for values in reader:
                if not values:
                    continue
                position += 1
                if len(values) != len(fields):
                    raise LedgerError(f"CSV {reader.line_num}행의 열 개수가 헤더와 일치하지 않습니다.",
                                      "빈 선택 열도 쉼표로 구분하고 쉼표가 든 값은 큰따옴표로 감싸세요.")
                identifier = f"TX-{uuid5(NAMESPACE_URL, f'budget-app/import/{fingerprint}/{position}').hex}"
                try:
                    entry = parse_csv_entry(dict(zip(fields, values, strict=True)), identifier, categories)
                except LedgerError as exc:
                    raise LedgerError(f"CSV {reader.line_num}행: {exc}", exc.hint) from exc
                yield position, entry.id, entry.date.isoformat(), json.dumps(entry.to_record(), ensure_ascii=False)
        except csv.Error as exc:
            raise LedgerError(f"CSV {reader.line_num}행 구문 오류 ({exc})", "따옴표의 짝과 필드 길이를 확인하세요.") from exc


def stage_rows(store: LedgerStore, stage: sqlite3.Connection, rows: Iterator[StageRow]) -> tuple[int, int]:
    stage.execute("PRAGMA temp_store = FILE")
    stage.execute("CREATE TABLE incoming (position INTEGER PRIMARY KEY, id TEXT UNIQUE, day TEXT, payload TEXT)")
    inserted = stage.executemany("INSERT INTO incoming VALUES (?, ?, ?, ?)", rows).rowcount
    with closing(store.transactions()) as existing:
        skipped = stage.executemany("DELETE FROM incoming WHERE id = ?", ((entry.id,) for entry in existing)).rowcount
    return inserted - skipped, skipped


def import_csv(store: LedgerStore, source: Path) -> tuple[int, int]:
    """Only publish once, after validating the entire snapshot and the existing ledger."""
    phase = "저장소 열기"
    result = None
    try:
        with store.session(), TemporaryDirectory(prefix=".csv-", dir=store.directory) as folder:
            phase = "CSV 원본 읽기"
            directory = Path(folder)
            snapshot = directory / "input.csv"
            fingerprint = snapshot_csv(source, snapshot)
            phase = "CSV 검증 및 중복 확인"
            with closing(sqlite3.connect(directory / "stage.sqlite")) as stage:
                with closing(csv_rows(snapshot, fingerprint, store.categories())) as rows:
                    added, skipped = stage_rows(store, stage, rows)
                if added:
                    phase = "임시 거래 파일 작성 및 동기화"
                    staged = stage.execute("SELECT payload FROM incoming ORDER BY day DESC, position DESC")
                    store.add_sorted(Transaction.from_record(json.loads(payload)) for (payload,) in staged)
                result = added, skipped
        return result
    except ReplacementError as exc:
        raise LedgerError(f"CSV 가져오기 실패 · 파일 교체 단계 · {exc}\n신규 반영 건수와 기존 거래 상태 미확인",
                          "list로 거래 내역을 확인하고 파일 권한과 백업을 점검하세요.") from exc
    except (LedgerError, OSError, sqlite3.Error) as exc:
        if result is not None:
            raise LedgerError(f"CSV 정리 실패 · {exc}\n신규 반영 {result[0]}건 · 중복 제외 {result[1]}건",
                              "거래는 처리됐습니다. 임시 폴더와 저장소 권한을 확인하세요.") from exc
        hint = exc.hint if isinstance(exc, LedgerError) else "경로, 파일 권한과 남은 저장 공간을 확인하세요."
        raise LedgerError(f"CSV 가져오기 실패 · {phase} · {exc}\n신규 반영 0건 · 기존 거래 변경 없음", hint) from exc
