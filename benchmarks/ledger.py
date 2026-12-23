"""Measure the ledger on a generated dataset. Run with python -m benchmarks.ledger."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from contextlib import closing
import cProfile
import csv
from datetime import date, timedelta
import gc
from itertools import count
import json
from pathlib import Path
import platform
import sqlite3
from shutil import copyfile
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from budget_app.csv_io import COLUMNS
from budget_app.models import DateRange, EntryType, Transaction
from budget_app.service import BudgetService
from budget_app.storage import LedgerStore


NEWEST = date(2026, 1, 31)
PER_DAY = 100
MARKER = "audit-marker"
MARKER_EVERY = 10_000
INDEX_LOOKUPS = 100
INDEX_QUERY = "SELECT id FROM tags WHERE tag = ? ORDER BY day DESC, position"


def transaction_id(position: int) -> str:
    return f"TX-{position:032x}"


def example_transaction(position: int) -> Transaction:
    kind: EntryType = "income" if position % 10 == 0 else "expense"
    category = "salary" if kind == "income" else ("food", "transport", "rent")[position % 3]
    tags = (MARKER,) if position % MARKER_EVERY == 0 else ("ordinary",)
    return Transaction(transaction_id(position), NEWEST - timedelta(days=position // PER_DAY),
                       kind, 1_000 + position % 10_000, category, f"예제 거래 {position}", tags)


def setup_fixture(root: Path, rows: int) -> tuple[LedgerStore, Path]:
    store = LedgerStore(root / "ledger")
    with store.session():
        store.write_transactions(example_transaction(position) for position in range(rows))
    source = root / "oldest-first.csv"
    with source.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        for position in reversed(range(rows)):
            entry = example_transaction(position)
            writer.writerow((entry.date.isoformat(), entry.type, entry.category, entry.amount,
                             entry.memo, ",".join(entry.tags)))
    return store, source


def expect(found: object, expected: object) -> None:
    if found != expected:
        raise RuntimeError(f"Benchmark result mismatch: expected {expected!r}, received {found!r}")


def measure(operation: Callable[[], object], expected: object, repeat: int, *, calls: int = 1) -> dict:
    samples = []
    for _ in range(repeat):
        start = perf_counter()
        for _ in range(calls):
            expect(operation(), expected)
        samples.append((perf_counter() - start) * 1000 / calls)
    return timing_report(samples, calls)


def timing_report(samples: list[float], calls: int) -> dict:
    return {"median_ms": round(median(samples), 6), "samples_ms": [round(value, 6) for value in samples],
            "calls_per_sample": calls}


def peak_memory(operation: Callable[[], object], expected: object) -> int:
    gc.collect()
    tracemalloc.start()
    try:
        expect(operation(), expected)
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def profile_hotspots(operation: Callable[[], object], expected: object) -> list[dict]:
    profiler = cProfile.Profile()
    expect(profiler.runcall(operation), expected)
    ranked = sorted(profiler.getstats(), key=lambda item: item.inlinetime, reverse=True)
    hotspots = []
    for item in ranked[:12]:
        code = item.code
        file, name = ("~", code) if isinstance(code, str) else (Path(code.co_filename).name, code.co_name)
        hotspots.append({"file": file, "function": name, "calls": item.callcount,
                         "self_ms": round(item.inlinetime * 1000, 3), "cumulative_ms": round(item.totaltime * 1000, 3)})
    return hotspots


def build_index(service: BudgetService, connection: sqlite3.Connection) -> None:
    with connection:
        connection.execute("CREATE TABLE tags(tag TEXT, day TEXT, position INTEGER, id TEXT)")
        connection.executemany("INSERT INTO tags VALUES (?, ?, ?, ?)", (
            (tag.casefold(), entry.date.isoformat(), position, entry.id)
            for position, entry in enumerate(service.entries())
            for tag in entry.tags
        ))
        connection.execute("CREATE INDEX tag_order ON tags(tag, day DESC, position, id)")


def benchmark(root: Path, rows: int, repeat: int) -> dict:
    store, csv_source = setup_fixture(root, rows)
    service = BudgetService(store)
    expected_ids = tuple(transaction_id(position) for position in range(0, rows, MARKER_EVERY))
    import_numbers = count()

    def full_tag_search() -> tuple[str, ...]:
        return tuple(entry.id for entry in service.entries(tag=MARKER))

    def import_fresh() -> tuple[int, int]:
        destination = LedgerStore(root / f"import-{next(import_numbers)}")
        return BudgetService(destination).import_file(csv_source)

    # Read identical original bytes before each mutation, outside the timer.
    original = root / "original.jsonl"
    copyfile(store.transaction_path, original)
    oldest = transaction_id(rows - 1)
    new_entry = example_transaction(rows)
    period = DateRange(NEWEST - timedelta(days=30), NEWEST - timedelta(days=24))

    def mutation(operation: Callable[[], None], expected_count: int) -> dict:
        samples = []
        for _ in range(repeat):
            copyfile(original, store.transaction_path)
            start = perf_counter()
            operation()
            samples.append((perf_counter() - start) * 1000)
            with store.transaction_path.open("rb") as stream:
                expect(sum(1 for _ in stream), expected_count)
        copyfile(original, store.transaction_path)
        return timing_report(samples, 1)

    timings = {
        "list_latest_20": measure(lambda: sum(1 for _ in service.entries(limit=20)), min(20, rows), repeat),
        "full_tag_search": measure(full_tag_search, expected_ids, repeat),
        "latest_month_summary": measure(lambda: service.summary("2026-01", 3).count, min(31 * PER_DAY, rows), repeat),
        "week_search": measure(lambda: sum(1 for _ in service.entries(period=period)),
                               max(0, min(rows, 31 * PER_DAY) - 24 * PER_DAY), repeat),
        "update_oldest": mutation(lambda: service.update(oldest, {"memo": "벤치마크 수정"}), rows),
        "delete_oldest": mutation(lambda: service.delete(oldest), rows - 1),
        "add": mutation(lambda: service.add(new_entry), rows + 1),
        "import_fresh_csv": measure(import_fresh, (rows, 0), repeat),
    }

    index_path = root / "tag-index.sqlite"
    with closing(sqlite3.connect(index_path)) as connection:
        start = perf_counter()
        build_index(service, connection)
        index_build_ms = round((perf_counter() - start) * 1000, 3)
        query_plan = [row[3] for row in connection.execute(f"EXPLAIN QUERY PLAN {INDEX_QUERY}", (MARKER,))]

        def index_search() -> tuple[str, ...]:
            return tuple(row[0] for row in connection.execute(INDEX_QUERY, (MARKER,)))

        timings["index_tag_search"] = measure(index_search, expected_ids, repeat, calls=INDEX_LOOKUPS)

    return {
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "system": f"{platform.system()} {platform.release()}",
        "fixture": {"rows": rows, "rows_per_day": PER_DAY, "tag_hits": len(expected_ids),
                    "jsonl_bytes": store.transaction_path.stat().st_size, "csv_bytes": csv_source.stat().st_size},
        "repeat": repeat,
        "timings": timings,
        "peak_python_bytes": {
            "stream_all": peak_memory(lambda: sum(1 for _ in service.entries()), rows),
            "materialize_all": peak_memory(lambda: len(list(service.entries())), rows),
        },
        "index_prototype": {"build_ms": index_build_ms, "bytes": index_path.stat().st_size,
                            "query_plan": query_plan, "matched_same_ids_in_order": True},
        "profile": {"full_tag_search": profile_hotspots(full_tag_search, expected_ids),
                    "import_fresh_csv": profile_hotspots(import_fresh, (rows, 0))},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-rows", "--rows", type=int, default=100_000)
    parser.add_argument("-repeat", "--repeat", type=int, default=3)
    parser.add_argument("-output", "--output", type=Path)
    args = parser.parse_args()
    if args.rows < 1 or args.repeat < 1:
        parser.error("rows and repeat must be positive integers")
    with TemporaryDirectory(prefix="allowance-benchmark-") as directory:
        report = benchmark(Path(directory), args.rows, args.repeat)
    output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    print(output, end="")


if __name__ == "__main__":
    main()
