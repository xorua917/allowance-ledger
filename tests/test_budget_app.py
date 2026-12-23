from __future__ import annotations

import ast
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import csv
from datetime import date
import inspect
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import get_type_hints
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from budget_app.cli import main
from budget_app.models import LedgerError, Transaction
from budget_app.reporting import cell_width
from budget_app.service import BudgetService
from budget_app.storage import LedgerStore


PROJECT = Path(__file__).resolve().parents[1]
CSV_COLUMNS = ("date", "type", "category", "amount", "memo", "tags")
TX_ID = re.compile(r"id=(TX-[0-9a-f]{32})")


class LedgerTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.data = self.root / "book"
        self.transactions = self.data / "transactions.jsonl"

    def run_cli(self, *args: str, stdin: str | None = None, expect: int = 0) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [sys.executable, "-m", "budget_app", "-data-dir", str(self.data), *args],
            input=stdin, capture_output=True, text=True, encoding="utf-8", timeout=15, cwd=PROJECT,
            env=os.environ | {"PYTHONIOENCODING": "utf-8"},
        )
        self.assertEqual(expect, result.returncode, f"{args}: {result.stdout}\n{result.stderr}")
        self.assertNotIn("Traceback", result.stderr)
        if expect:
            self.assertIn("[오류]", result.stderr)
            self.assertIn("[힌트]", result.stderr)
        return result

    def add(self, day: str, *, kind: str = "expense", category: str = "food", amount: int = 5000,
            memo: str = "", tags: str = "") -> str:
        stdin = "\n".join([day, kind, category, str(amount), memo, tags, ""])
        result = self.run_cli("add", stdin=stdin)
        identifier = TX_ID.search(result.stdout)
        if identifier is None:
            self.fail(f"Missing ID in {result.stdout!r}")
        return identifier[1]

    def entries(self) -> list[dict]:
        return [json.loads(line) for line in self.transactions.read_text(encoding="utf-8").splitlines()]

    def input_csv(self, rows: list[tuple], *, name: str = "incoming.csv", columns: tuple[str, ...] = CSV_COLUMNS,
                  encoding: str = "utf-8") -> Path:
        path = self.root / name
        with path.open("w", encoding=encoding, newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(columns)
            writer.writerows(rows)
        return path

    def test_help_on_every_command_and_alias(self) -> None:
        commands = [(), ("add",), ("list",), ("search",), ("update",), ("delete",), ("summary",),
                    ("budget",), ("budget", "set"), ("budget", "list"), ("category",), ("category", "add"),
                    ("category", "list"), ("category", "remove"), ("import",), ("export",), ("backup",),
                    ("recurring",), ("recurring", "add"), ("recurring", "list"), ("recurring", "generate")]
        for command in commands:
            with self.subTest(command=command):
                self.assertIn("usage:", self.run_cli(*command, "-help").stdout)
        self.assertIn("-limit", self.run_cli("list", "--help").stdout)
        self.assertFalse(self.data.exists())

    def test_storage_directory_after_nested_command(self) -> None:
        alternate = self.root / "different book"
        self.run_cli("budget", "set", "-month", "2026-01", "-amount", "10000", "--data-dir", str(alternate))
        self.assertTrue((alternate / "budgets.jsonl").is_file())
        self.assertFalse(self.data.exists())

    def test_add_initialization_and_cross_process_persistence(self) -> None:
        identifier = self.add("2026-01-15", amount=15000, memo="점심", tags="meal, 점심, meal")
        output = self.run_cli("list").stdout
        self.assertIn(identifier, output)
        self.assertIn("15,000", output)
        self.assertEqual(self.entries(), [{
            "id": identifier, "date": "2026-01-15", "type": "expense", "amount": 15000, "category": "food",
            "memo": "점심", "tags": ["meal", "점심"],
        }])
        self.assertTrue({"transactions.jsonl", "categories.jsonl", "budgets.jsonl"}
                        .issubset(path.name for path in self.data.iterdir()))

    def test_empty_category_file_requires_registration(self) -> None:
        self.run_cli("category", "list")
        (self.data / "categories.jsonl").write_bytes(b"")
        self.assertIn("category add", self.run_cli("category", "list").stdout)
        invalid = self.run_cli("add", stdin="2026-01-15\nexpense\nfood\n100\n\n\n", expect=2)
        self.assertIn("미등록", invalid.stderr)
        self.assertEqual(self.entries(), [])
        self.run_cli("category", "add", stdin="식비\n")
        self.add("2026-01-16", category="식비")
        self.assertEqual(self.entries()[0]["category"], "식비")

    def test_invalid_date_type_amount_category_and_eof(self) -> None:
        cases = [
            ("2026-02-29\n", "날짜 형식"),
            ("20260115\n", "날짜 형식"),
            ("2026-01-15\ntransfer\n", "거래 타입"),
            ("2026-01-15\nexpense\nfood\n0\n", "양수 정수"),
            ("2026-01-15\nexpense\nfood\n-10\n", "양수 정수"),
            ("2026-01-15\nexpense\nfood\n1.5\n", "양수 정수"),
            ("2026-01-15\nexpense\nunknown\n1000\n\n\n", "미등록"),
            ("", "입력이 끝났습니다"),
        ]
        for stdin, error in cases:
            with self.subTest(stdin=stdin):
                self.assertIn(error, self.run_cli("add", stdin=stdin, expect=2).stderr)
        self.assertEqual(self.entries(), [])

    def test_listing_latest_first_ties_default_and_custom_limit(self) -> None:
        older = self.add("2026-01-01")
        first = self.add("2026-01-30")
        last = self.add("2026-01-30")
        output = self.run_cli("list", "--limit", "2").stdout
        self.assertLess(output.index(last), output.index(first))
        self.assertNotIn(older, output)
        template = self.entries()[0]
        with self.transactions.open("a", encoding="utf-8") as stream:
            for index in range(25):
                row = template | {"id": f"TX-extra-{index}", "date": "2025-01-01"}
                stream.write(json.dumps(row) + "\n")
        self.assertEqual(len(self.run_cli("list").stdout.strip().splitlines()) - 2, 20)
        self.run_cli("list", "-limit", "0", expect=2)

    def test_listing_limit_stops_before_a_later_invalid_row(self) -> None:
        identifier = self.add("2026-01-01")
        with self.transactions.open("ab") as stream:
            stream.write(b"bad-json\n")
        self.assertIn(identifier, self.run_cli("list", "-limit", "1").stdout)
        self.assertIn("2행", self.run_cli("list", expect=2).stderr)
        self.assertTrue(self.transactions.read_bytes().endswith(b"bad-json\n"))

    def test_search_combines_all_conditions_and_is_latest_first(self) -> None:
        included = self.add("2026-01-31", memo="Lunch 점심", tags="WORK,meal")
        older = self.add("2026-01-01", memo="점심 Lunch", tags="meal,work")
        alternatives = [
            self.add("2026-02-01", memo="lunch", tags="work"),
            self.add("2026-01-09", kind="income", memo="lunch", tags="work"),
            self.add("2026-01-10", category="transport", memo="lunch", tags="work"),
            self.add("2026-01-10", memo="tea", tags="work"),
            self.add("2026-01-10", memo="lunch", tags="home"),
        ]
        output = self.run_cli("search", "-from", "2026-01-01", "--to", "2026-01-31", "-category", "food",
                              "-type", "expense", "-q", "lunch", "-tag", "Work").stdout
        self.assertLess(output.index(included), output.index(older))
        for excluded in alternatives:
            self.assertNotIn(excluded, output)
        self.assertIn("거래 내역이 없습니다", self.run_cli("search", "-from", "2030-01-01").stdout)
        self.run_cli("search", "-from", "2026-01-31", "-to", "2026-01-01", expect=2)

    def test_search_generator_reads_on_iteration(self) -> None:
        identifier = self.add("2026-01-01", memo="점심")
        with self.transactions.open("ab") as stream:
            stream.write(b"bad-json\n")
        service = BudgetService(LedgerStore(self.data))
        self.assertTrue(inspect.isgeneratorfunction(service.entries))
        self.assertTrue(inspect.isgeneratorfunction(service.store.transactions))
        with closing(service.entries(keyword="점심")) as entries:
            self.assertEqual(next(entries).id, identifier)
            with self.assertRaises(LedgerError):
                next(entries)

    def test_update_preserves_id_reorders_date_and_can_clear_optional_fields(self) -> None:
        updated = self.add("2026-01-02", memo="기존", tags="해제")
        other = self.add("2026-01-04")
        self.run_cli("update", "-id", updated, "-date", "2026-01-06", "--amount", "8000", "-memo", "", "-tags", "")
        rows = self.entries()
        self.assertEqual([row["id"] for row in rows], [updated, other])
        self.assertEqual((rows[0]["amount"], rows[0]["memo"], rows[0]["tags"]), (8000, "", []))
        self.assertEqual(rows[0]["category"], "food")
        self.run_cli("update", "-id", updated, expect=2)

    def test_delete_and_unknown_ids_leave_original_bytes(self) -> None:
        deleted = self.add("2026-01-01")
        retained = self.add("2026-01-02")
        self.run_cli("delete", "--id", deleted)
        self.assertEqual([row["id"] for row in self.entries()], [retained])
        before = self.transactions.read_bytes()
        for command in (("delete", "-id", deleted), ("update", "-id", deleted, "-amount", "123")):
            self.assertIn("거래 ID를 찾을 수 없습니다", self.run_cli(*command, expect=2).stderr)
            self.assertEqual(self.transactions.read_bytes(), before)

    def test_failed_atomic_replace_preserves_transaction_file(self) -> None:
        identifier = self.add("2026-01-05")
        before = self.transactions.read_bytes()
        service = BudgetService(LedgerStore(self.data))
        with patch("budget_app.storage.os.replace", side_effect=OSError("simulated replace failure")) as swap:
            with self.assertRaises(OSError):
                service.update(identifier, {"amount": 9999})
            with self.assertRaises(OSError):
                service.delete(identifier)
        self.assertEqual(swap.call_count, 2)
        self.assertEqual(self.transactions.read_bytes(), before)
        self.assertEqual(list(self.data.glob(".transactions.jsonl.*.tmp")), [])

    def test_concurrent_appends_preserve_both_transactions(self) -> None:
        with ThreadPoolExecutor(max_workers=2) as pool:
            identifiers = set(pool.map(self.add, ["2026-01-10", "2026-01-09"]))
        self.assertEqual(len(identifiers), 2)
        self.assertEqual({row["id"] for row in self.entries()}, identifiers)

    def test_summary_month_and_top_exclude_other_months(self) -> None:
        self.add("2026-01-01", kind="income", category="salary", amount=50000)
        self.add("2026-01-31", category="transport", amount=12000)
        self.add("2026-01-30", amount=5000)
        self.add("2026-02-01", amount=100000)
        result = self.run_cli("summary", "--month", "2026-01", "-top", "1").stdout
        for line in ("총 수입: 50,000원", "총 지출: 17,000원", "잔액: 33,000원", "1) transport 12,000원"):
            self.assertIn(line, result)
        self.assertNotIn(") food", result)
        self.assertIn("데이터 없음", self.run_cli("summary", "-month", "2026-03").stdout)
        self.run_cli("summary", "-month", "2026-13", expect=2)

    def test_budget_persistence_threshold_and_warning(self) -> None:
        self.run_cli("budget", "set", "-month", "2026-01", "--amount", "10000")
        self.assertIn("10,000원", self.run_cli("budget", "list", "-month", "2026-01").stdout)
        self.add("2026-01-01", amount=10000)
        result = self.run_cli("summary", "-month", "2026-01").stdout
        self.assertIn("사용률 100.0%", result)
        self.assertNotIn("[경고]", result)
        self.add("2026-01-02", amount=5000)
        self.assertIn("사용률 150.0%", self.run_cli("summary", "-month", "2026-01").stdout)
        self.assertIn("5,000원 초과", self.run_cli("summary", "-month", "2026-01").stdout)
        self.assertEqual(json.loads((self.data / "budgets.jsonl").read_text(encoding="utf-8"))["amount"], 10000)

    def test_category_create_list_and_protect_in_use(self) -> None:
        self.run_cli("category", "add", stdin="교통비\n")
        self.assertIn("교통비", self.run_cli("category", "list").stdout)
        self.run_cli("category", "add", stdin="교통비\n", expect=2)
        identifier = self.add("2026-01-01", category="교통비")
        result = self.run_cli("category", "remove", stdin="교통비\n", expect=2)
        self.assertIn("사용 중", result.stderr)
        self.run_cli("update", "-id", identifier, "-category", "transport")
        self.run_cli("category", "remove", stdin="교통비\n")
        self.assertNotIn("교통비", self.run_cli("category", "list").stdout)

    def test_csv_round_trip_quoted_utf8_and_duplicate_import(self) -> None:
        source = self.input_csv([("2026-01-05", "expense", "food", 15000, "점심, 저녁\n메모", "meal,회사"),
                                 ("2026-01-27", "income", "salary", 300000, '용돈 "받음"', "")], encoding="utf-8-sig")
        self.assertIn("imported=2, skipped=0", self.run_cli("import", "--from", str(source)).stdout)
        self.assertIn("imported=0, skipped=2", self.run_cli("import", "-from", str(source)).stdout)
        out = self.root / "export.csv"
        self.assertIn("(2 records)", self.run_cli("export", "-out", str(out), "-month", "2026-01").stdout)
        self.assertFalse(out.read_bytes().startswith(b"\xef\xbb\xbf"))
        with out.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            self.assertEqual(tuple(reader.fieldnames or ()), CSV_COLUMNS)
            rows = list(reader)
        self.assertEqual([row["date"] for row in rows], ["2026-01-27", "2026-01-05"])
        self.assertEqual((rows[1]["memo"], rows[1]["tags"]), ("점심, 저녁\n메모", "meal,회사"))

    def test_csv_required_only_headers_and_invalid_batch_are_handled(self) -> None:
        minimal = self.input_csv([("2026-01-07", "expense", "food", 1500)], columns=CSV_COLUMNS[:4])
        self.run_cli("import", "-from", str(minimal))
        self.assertEqual((self.entries()[0]["memo"], self.entries()[0]["tags"]), ("", []))
        previous = self.transactions.read_bytes()
        invalid = self.input_csv([("2026-01-08", "expense", "food", 2000, "", ""),
                                  ("2026-01-09", "expense", "unregistered", 2000, "", "")], name="bad.csv")
        result = self.run_cli("import", "-from", str(invalid), expect=2)
        self.assertIn("CSV 3행", result.stderr)
        self.assertEqual(self.transactions.read_bytes(), previous)
        self.assertEqual(list(self.data.glob(".csv-*")), [])
        wrong_header = self.input_csv([("2026-01-08", "expense")], name="missing.csv", columns=("date", "type"))
        self.assertIn("CSV 헤더", self.run_cli("import", "-from", str(wrong_header), expect=2).stderr)

    def test_csv_explicit_range_and_existing_file_protection(self) -> None:
        self.add("2026-01-04")
        self.add("2026-01-05")
        out = self.root / "subset.csv"
        self.run_cli("export", "-out", str(out), expect=2)
        self.run_cli("export", "-out", str(out), "-from", "2026-01-05", expect=2)
        self.assertFalse(out.exists())
        output = self.run_cli("export", "-out", str(out), "-from", "2026-01-05", "--to", "2026-01-05")
        self.assertIn("(1 records)", output.stdout)
        previous = out.read_bytes()
        self.run_cli("export", "-out", str(out), "-month", "2026-01", expect=2)
        self.assertEqual(out.read_bytes(), previous)

    def test_backup_contains_a_timestamp_and_exact_data(self) -> None:
        self.add("2026-01-12")
        self.run_cli("backup")
        archive, = (self.data / "backups").glob("*.zip")
        self.assertRegex(archive.name, r"allowance-\d{8}T\d{12}Z\.zip")
        with ZipFile(archive) as bundle:
            self.assertIsNone(bundle.testzip())
            self.assertEqual(set(bundle.namelist()),
                             {"transactions.jsonl", "categories.jsonl", "budgets.jsonl", "recurring.jsonl"})
            self.assertEqual(bundle.read("transactions.jsonl"), self.transactions.read_bytes())

    def test_recurring_generation_clamps_month_end_and_skips_replays(self) -> None:
        self.run_cli("recurring", "add", stdin="31\nexpense\nrent\n12000\n월세\nfixed\n")
        self.assertIn("매월 31일", self.run_cli("recurring", "list").stdout)
        self.assertIn("generated=1, skipped=0", self.run_cli("recurring", "generate", "-month", "2024-02").stdout)
        self.assertIn("generated=0, skipped=1", self.run_cli("recurring", "generate", "-month", "2024-02").stdout)
        self.run_cli("recurring", "generate", "-month", "2024-03")
        self.assertEqual([row["date"] for row in self.entries()], ["2024-03-31", "2024-02-29"])
        self.assertNotEqual(self.entries()[0]["id"], self.entries()[1]["id"])

    def test_table_aligns_korean_and_english_columns(self) -> None:
        self.run_cli("category", "add", stdin="준비물\n")
        self.add("2026-01-02", category="준비물", memo="공책")
        self.add("2026-01-01", category="food", memo="Snack")
        output = self.run_cli("list").stdout.splitlines()
        expected = [cell_width(piece) for piece in output[0].split("|")[:-1]]
        for line in output[2:]:
            self.assertEqual(expected, [cell_width(piece) for piece in line.split("|")[:-1]])

    def test_standard_library_module_structure_and_python_310_syntax(self) -> None:
        package = PROJECT / "budget_app"
        for name in ("models", "storage", "service", "cli"):
            self.assertTrue((package / f"{name}.py").is_file())
        for source in package.glob("*.py"):
            tree = ast.parse(source.read_text(encoding="utf-8"), filename=source.name, feature_version=(3, 10))
            for node in ast.walk(tree):
                imports = []
                if isinstance(node, ast.Import):
                    imports = [alias.name for alias in node.names]
                if isinstance(node, ast.ImportFrom) and node.level == 0:
                    if node.module is None:
                        self.fail(f"Missing module name in {source}")
                    imports = [node.module]
                for name in imports:
                    self.assertIn(name.partition(".")[0], sys.stdlib_module_names, str(source))
        hints = get_type_hints(Transaction)
        self.assertIs(hints["date"], date)
        self.assertIs(hints["amount"], int)
        self.assertTrue(hasattr(main, "__wrapped__"))
        help_error = self.run_cli("summary", expect=2)
        self.assertIn("summary -help", help_error.stderr)

    def test_readme_contains_run_storage_commands_and_csv_contract(self) -> None:
        readme = (PROJECT / "README.md").read_text(encoding="utf-8")
        for content in ("python -m budget_app", "transactions.jsonl", "categories.jsonl", "budgets.jsonl",
                        "date,type,category,amount,memo,tags", "-data-dir", "update -id", "UTF-8"):
            self.assertIn(content, readme)


if __name__ == "__main__":
    unittest.main()
