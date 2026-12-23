"""Real file/CLI checks and isolated fault injection for the publication boundary."""
from __future__ import annotations

from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from budget_app.cli import cli_errors, main
from budget_app.models import DateRange, LedgerError, RecurringRule, Transaction
from budget_app.reporting import align_cell, compact_entry_lines, display_width, table_lines
from budget_app.service import BudgetService
from budget_app.storage import LedgerStore, lock_file


HEADER = "date,type,category,amount,memo,tags\n"
GOOD = '2026-02-15,expense,food,3500,"빵, 우유",meal\n'


class IntegrityTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.store = LedgerStore(self.root / "data")
        self.service = BudgetService(self.store)
        self.entry = Transaction("TX-first", date(2026, 2, 1), "expense", 500, "food")
        self.service.add(self.entry)
        self.path = self.store.transaction_path
        self.csv = self.root / "교환.csv"

    def snapshot(self) -> dict[str, bytes]:
        return {p.name: p.read_bytes() for p in self.store.directory.glob("*.jsonl")}

    def assert_clean(self, before: dict[str, bytes]) -> None:
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list(self.store.directory.glob("*.tmp")), [])
        self.assertEqual(list(self.store.directory.glob(".csv-*")), [])
        with patch("budget_app.storage.LOCK_TIMEOUT", 0), self.store.session():
            pass  # Reacquire the OS lock without waiting. Its file may stay in place.

    def reject(self, *args: str) -> str:
        err, out = StringIO(), StringIO()
        with redirect_stderr(err), redirect_stdout(out):
            status = main(["-data-dir", str(self.store.directory), *args])
        self.assertEqual(status, 2)
        self.assertNotIn("Traceback", err.getvalue())
        self.assertIn("[오류]", err.getvalue())
        self.assertIn("[힌트]", err.getvalue())
        self.assertNotIn("[완료]", out.getvalue())
        return err.getvalue()

    def test_bad_patch_and_invalid_identifiers(self) -> None:
        before = self.snapshot()
        cases = [("update", "-id", "missing", "-amount", "20"), ("delete", "-id", "missing"),
                 ("update", "-id", self.entry.id, "-date", "2026-02-29"),
                 ("update", "-id", self.entry.id, "-category", "unknown"),
                 ("update", "-id", self.entry.id, "-amount", "-4"),
                 ("update", "-id", self.entry.id, "-type", "bad"),
                 ("list", "-limit", "9" * 23)]
        for args in cases:
            with self.subTest(args=args):
                self.reject(*args)
                self.assert_clean(before)
        with self.assertRaises(LedgerError):
            self.service.update(self.entry.id, {"amount": 0})
        self.assert_clean(before)

    def test_duplicate_id_and_invalid_tail_cannot_be_published(self) -> None:
        first = self.path.read_bytes()
        for tail in (first, b"broken\n", b"[]\n", b"\xff\n", first.replace(b"2026-02-01", b"2026-03-15")):
            with self.subTest(tail=tail[:20]):
                self.path.write_bytes(first + tail)
                before = self.snapshot()
                for args in [("update", "-id", self.entry.id, "-amount", "20"), ("delete", "-id", self.entry.id)]:
                    self.reject(*args)
                    self.assert_clean(before)
        with self.assertRaises(LedgerError):
            self.service.add(self.entry)

    def test_date_patch_and_same_day_order(self) -> None:
        other = Transaction("TX-second", self.entry.date, "income", 3000, "salary")
        self.service.add(other)
        self.service.update(self.entry.id, {"date": self.entry.date, "amount": 700})
        self.assertEqual([e.id for e in self.service.entries()], [other.id, self.entry.id])
        self.service.update(self.entry.id, {"date": date(2026, 2, 2)})
        self.assertEqual([e.id for e in self.service.entries()], [self.entry.id, other.id])

    def test_non_date_update_uses_one_scan_and_checks_the_whole_stream(self) -> None:
        with patch.object(self.store, "transactions", wraps=self.store.transactions) as scans:
            self.service.update(self.entry.id, {"memo": "한 번만 읽기"})
            self.assertEqual(scans.call_count, 1)
        self.assertEqual([e.memo for e in self.service.entries()], ["한 번만 읽기"])

    def test_recurring_reference_and_replay_after_date_edit(self) -> None:
        self.service.add_rule(RecurringRule("RR-1", 31, "expense", 8000, "rent", "월세", ()))
        before = self.snapshot()
        for name in ("food", "rent", "missing"):
            with self.subTest(name=name), self.assertRaises(LedgerError):
                self.service.remove_category(name)
        self.assert_clean(before)
        self.assertEqual(self.service.generate("2026-02"), (1, 0))
        with closing(self.service.entries(category="rent")) as rows:
            generated = next(rows)
        self.assertEqual(generated.date, date(2026, 2, 28))
        self.service.update(generated.id, {"date": date(2026, 3, 1)})
        moved = self.snapshot()
        self.assertEqual(self.service.generate("2026-02"), (0, 1))
        self.assert_clean(moved)
        self.assertEqual(self.service.generate("2026-03"), (1, 0))
        self.assertEqual(len({e.id for e in self.service.entries()}), 3)

    def test_failures_during_write_sync_and_replace(self) -> None:
        self.service.add(Transaction("TX-retained", date(2026, 2, 2), "income", 500, "salary"))
        before = self.snapshot()
        self.csv.write_text(HEADER + GOOD, encoding="utf-8")
        real_open = Path.open
        readers = []

        def fail_write(path: Path, *args, **kwargs):
            stream = real_open(path, *args, **kwargs)
            if path == self.path and args and args[0] == "rb":
                readers.append(stream)
            if path.suffix == ".tmp" and args[0] == "w":
                stream.write = unittest.mock.Mock(side_effect=OSError("disk full"))
            return stream

        for case in ("write", "fsync", "replace"):
            fault = (patch.object(Path, "open", fail_write) if case == "write"
                     else patch(f"budget_app.storage.os.{case}", side_effect=OSError(case)))
            with self.subTest(case=case), fault:
                self.reject("update", "-id", self.entry.id, "-amount", "2000")
                self.reject("delete", "-id", self.entry.id)
                msg = self.reject("import", "-from", str(self.csv))
                self.assertIn("미확인" if case == "replace" else "신규 반영 0건", msg)
                self.assertIn("파일 교체 단계" if case == "replace" else "임시 거래 파일", msg)
            if case == "write":
                self.assertTrue(readers)
                self.assertTrue(all(stream.closed for stream in readers), "Open JSONL reader after failed write")
            self.assert_clean(before)

    def test_real_storage_path_error_and_lock_deadline(self) -> None:
        before = self.snapshot()
        self.csv.write_bytes(b"x")
        self.reject("list", "--data-dir", str(self.csv))
        self.assertEqual(self.csv.read_bytes(), b"x")
        with lock_file(self.store.directory / ".ledger.lock"), patch("budget_app.storage.LOCK_TIMEOUT", 0.02):
            self.assertIn("사용 중", self.reject("delete", "-id", self.entry.id))
        self.assert_clean(before)

    def test_csv_errors_report_position_and_reject_entire_batch(self) -> None:
        cases = [
            (b"date,amount\n", "헤더"),
            ((HEADER.rstrip() + ",date\n").encode(), "헤더"),
            ((HEADER + GOOD).encode() + b"\xff\n", "3행"),
            ((HEADER + GOOD + '2026-02-01,expense,food,3,"unfinished,\n').encode(), "3행"),
            ((HEADER + GOOD + '2026-02-01,expense,food,3,"closed"x,\n').encode(), "3행"),
            ((HEADER + GOOD + "2026-02-01,expense,food,3\n").encode(), "열 개수"),
            ((HEADER + GOOD + "2026-02-01,expense,food,3,,,extra\n").encode(), "열 개수"),
            ((HEADER + GOOD.replace("빵, 우유", "빵\n우유") + GOOD.replace("food", "bad")).encode(), "4행"),
        ]
        for old, new in (("02-15", "02-30"), ("food", "unknown"), ("expense", "transfer"),
                         ("3500", "-1"), ("3500", "0"), ("3500", "1.0")):
            cases.append(((HEADER + GOOD + GOOD.replace(old, new)).encode(), "3행"))
        before = self.snapshot()
        for raw, expected in cases:
            with self.subTest(expected=expected, raw=raw[-24:]):
                self.csv.write_bytes(raw)
                msg = self.reject("import", "-from", str(self.csv))
                self.assertIn(expected, msg)
                self.assertIn("신규 반영 0건 · 기존 거래 변경 없음", msg)
                self.assert_clean(before)
        self.assertEqual(list(self.service.entries()), [self.entry])

    def test_source_failure_and_corrupt_destination(self) -> None:
        before = self.snapshot()
        self.assertIn("원본 읽기", self.reject("import", "-from", str(self.csv)))
        self.assert_clean(before)
        self.csv.write_text(HEADER + GOOD, encoding="utf-8")
        self.path.write_bytes(b"{bad data")
        damaged = self.snapshot()
        self.assertIn("transactions.jsonl 1행", self.reject("import", "-from", str(self.csv)))
        self.assert_clean(damaged)

    def test_optional_columns_bom_replay_export_and_backup(self) -> None:
        self.csv.write_text('category,date,amount,type,memo\n\nfood,2026-02-02,42,expense,"가, ""나""\n다"\n',
                            encoding="utf-8-sig", newline="")
        self.assertEqual(self.service.import_file(self.csv), (1, 0))
        self.assertEqual(self.service.import_file(self.csv), (0, 1))
        out = self.root / "report.csv"
        self.assertEqual(self.service.export_file(out, DateRange.month("2026-02")), 2)
        raw = out.read_bytes()
        self.assertTrue(raw.startswith(HEADER.rstrip().encode()))
        self.reject("export", "-month", "2026-02", "-out", str(out))
        self.assertEqual(out.read_bytes(), raw)
        copy = BudgetService(LedgerStore(self.root / "copy"))
        self.assertEqual(copy.import_file(out), (2, 0))
        row = list(copy.entries())[0]
        self.assertEqual((row.memo, row.tags), ('가, "나"\n다', ()))
        self.service.set_budget("2026-02", 3000)
        self.service.add_rule(RecurringRule("RR-01", 15, "income", 1000, "salary", "월초", ()))
        with ZipFile(self.service.backup()) as bundle:
            self.assertIsNone(bundle.testzip())
            self.assertEqual({name: bundle.read(name) for name in bundle.namelist()}, self.snapshot())

    def test_lazy_reads_end_at_limit_date_or_explicit_close(self) -> None:
        self.service.add(Transaction("TX-later", date(2026, 2, 7), "expense", 100, "food", "Tea", ("Tea",)))
        with self.path.open("ab") as stream:
            stream.write(b"\xff\n")
        before = self.snapshot()
        with patch.object(self.store, "session", side_effect=AssertionError("early I/O")):
            lazy = self.service.entries()
            lazy.close()
        for mode in ("standard", "compact"):
            with self.subTest(mode=mode):
                with closing(self.service.entries(limit=1, keyword="tea", tag="TEA")) as rows:
                    lines = table_lines(rows) if mode == "standard" else compact_entry_lines(rows, 38)
                    self.assertIn("TX-later", "\n".join(lines))
                self.assert_clean(before)
        period = DateRange(start=date(2026, 2, 2))
        self.assertEqual([e.id for e in self.service.entries(period=period)], ["TX-later"])
        with closing(self.service.entries()) as rows:
            next(rows)
        self.assert_clean(before)
        self.assertIn("3행", self.reject("list"))
        self.assert_clean(before)

    def test_print_failure_closes_reader_and_releases_lock(self) -> None:
        before = self.snapshot()
        def interrupted_output(lines):
            next(iter(lines))
            raise RuntimeError("output interrupted")

        with (patch("budget_app.cli.show", side_effect=interrupted_output),
              self.assertRaisesRegex(RuntimeError, "output interrupted")):
            main(["list", "-data-dir", str(self.store.directory)])
        self.assert_clean(before)

    def test_error_decorator_preserves_metadata_interrupt_and_diagnostics(self) -> None:
        @cli_errors
        def fail(problem: Exception | KeyboardInterrupt) -> int:
            """Example."""
            raise problem

        self.assertEqual((fail.__name__, fail.__doc__), ("fail", "Example."))
        with redirect_stderr(StringIO()) as err:
            self.assertEqual(fail(KeyboardInterrupt()), 130)
            self.assertEqual(fail(OSError("permission")), 2)
        self.assertIn("[중단]", err.getvalue())
        with self.assertRaises(RuntimeError):
            fail(RuntimeError("internal"))

    def test_display_units_survive_alignment_and_truncation(self) -> None:
        for unit in ("👩🏽‍💻", "🇰🇷", "e\u0301", "교"):
            text = align_cell(unit + "장거리교통비", 4)
            self.assertTrue(text.startswith(unit))
            self.assertIn("…", text)
            self.assertEqual(display_width(text), 4)
