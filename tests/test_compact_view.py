from __future__ import annotations

from datetime import date
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from budget_app.models import EntryType, Transaction
from budget_app.reporting import compact_entry_lines, display_width
from budget_app.service import BudgetService
from budget_app.storage import LedgerStore


PROJECT = Path(__file__).resolve().parents[1]


class CompactViewTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.store = LedgerStore(self.root)
        self.service = BudgetService(self.store)

    def run_cli(self, *args: str, columns: int = 80, expect: int = 0) -> subprocess.CompletedProcess[str]:
        environment = {**os.environ, "COLUMNS": str(columns), "PYTHONIOENCODING": "utf-8"}
        result = subprocess.run(
            [sys.executable, "-m", "budget_app", "-data-dir", str(self.root), *args],
            cwd=PROJECT, env=environment, encoding="utf-8", capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, expect, result.stderr)
        return result

    def record(self, day: int, amount: int, *, kind: EntryType = "expense",
               category: str = "food", memo: str = "", tags: tuple[str, ...] = ()) -> Transaction:
        entry = Transaction(f"TX-{day:032x}", date(2026, 1, day), kind, amount, category, memo, tags)
        self.service.add(entry)
        return entry

    def test_standard_is_still_the_default(self) -> None:
        self.record(1, 300000, kind="income", category="salary")
        self.record(15, 45000)
        self.service.set_budget("2026-01", 40000)
        for args in (("list",), ("search", "-tag", "missing"), ("summary", "-month", "2026-01")):
            with self.subTest(command=args[0]):
                self.assertEqual(self.run_cli(*args).stdout, self.run_cli(*args, "-view", "standard").stdout)
        self.assertEqual(self.run_cli("summary", "-month", "2026-01").stdout.splitlines(), [
            "2026-01 월별 요약",
            "총 수입: 300,000원",
            "총 지출: 45,000원",
            "잔액: 255,000원",
            "예산: 40,000원 (사용률 112.5%)",
            "[경고] 월 예산을 5,000원 초과했습니다.",
            "지출 TOP",
            "1) food 45,000원",
        ])

    def test_list_and_search_keep_order_filters_and_complete_ids(self) -> None:
        income = self.record(1, 300000, kind="income", category="salary", memo="용돈")
        expense = self.record(15, 45000, memo="점심, 장보기", tags=("meal", "work"))
        self.record(18, 15000, category="transport", memo="교통비")
        for columns in (40, 80, 120):
            with self.subTest(columns=columns):
                text = self.run_cli("list", "-view", "compact", columns=columns).stdout
                self.assertEqual(text.count(expense.id), 1)
                self.assertLess(text.index(expense.id), text.index(income.id))
                self.assertIn("지출 · food", text)
                self.assertIn("-45,000원", text)
                self.assertIn("+300,000원", text)
                self.assertIn("#meal #work", text)
                self.assertNotIn("\x1b", text)
                self.assertTrue(all(display_width(line) <= columns for line in text.splitlines()))
        filtered = self.run_cli(
            "search", "-category", "food", "-q", "점심", "-tag", "MEAL", "--view", "compact",
        ).stdout
        self.assertIn(expense.id, filtered)
        self.assertNotIn(income.id, filtered)
        self.assertEqual(
            self.run_cli("search", "-tag", "missing", "-view", "compact").stdout.strip(),
            "거래 내역이 없습니다.",
        )

    def test_narrow_layout_wraps_long_text_with_combining_marks_and_emoji(self) -> None:
        category = "교통 Reimbursements 장거리교통비"
        self.service.add_category(category)
        accents = "e\u0301"
        jamo = "\u1100\u1161\u11a8"
        emoji = "👩🏽‍💻"
        flag = "🇰🇷"
        keycap = "1️⃣"
        long_tag = "장거리환승" * 9
        entry = self.record(4, 2500, category=category, memo=f"월요일\n{accents} {jamo} {emoji} {flag} {keycap}",
                            tags=(long_tag, "office"))
        text = self.run_cli("list", "-view", "compact", columns=32).stdout
        lines = text.splitlines()
        self.assertIn(entry.id, lines)
        self.assertTrue(all(display_width(line) <= 32 for line in lines if line != entry.id))
        self.assertIn("#" + long_tag, re.sub(r"\s", "", text))
        for value, expected in ((accents, 1), (jamo, 2), (emoji, 2), (flag, 2), (keycap, 2), ("교통", 4)):
            with self.subTest(value=value):
                self.assertEqual(display_width(value), expected)
                self.assertTrue(any(value in line for line in lines))

    def test_summary_handles_exact_budget_overage_and_empty_month(self) -> None:
        self.service.set_budget("2026-01", 10000)
        self.service.set_budget("2026-03", 10000)
        self.record(6, 10000)
        exact = self.run_cli("summary", "-month", "2026-01", "-view", "compact").stdout
        self.assertIn("100.0%", exact)
        self.assertIn("-10,000원", exact)
        self.assertNotIn("[경고]", exact)
        self.record(7, 5000, category="transport")
        over = self.run_cli("summary", "-month", "2026-01", "-top", "1", "-view", "compact").stdout
        names = ("MONTHLY LEDGER", "수입", "지출", "잔액", "월 예산", "사용 금액", "사용률", "[경고]", "지출 상위 카테고리")
        positions = [over.index(label) for label in names]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("150.0%", over)
        self.assertIn("[경고] 월 예산 5,000원 초과", over)
        self.assertIn("01  food", over)
        self.assertNotIn("transport", over)
        empty = self.run_cli("summary", "-month", "2026-02", "-view", "compact").stdout
        self.assertIn("데이터 없음", empty)
        self.assertIn("미설정", empty)
        funded = self.run_cli("summary", "-month", "2026-03", "-view", "compact").stdout
        self.assertIn("데이터 없음", funded)
        self.assertIn("0.0%", funded)
        self.assertNotIn("[경고]", funded)

    def test_compact_read_does_not_read_past_limit(self) -> None:
        entry = self.record(1, 1500)
        with self.store.transaction_path.open("ab") as stream:
            stream.write(b"broken JSONL\n")
        self.assertIn(entry.id, self.run_cli("list", "-limit", "1", "-view", "compact").stdout)

    def test_formatter_yields_first_entry_before_reading_another(self) -> None:
        entry = self.record(1, 1500)

        def source():
            yield entry
            self.fail("Read the next entry before yielding the first ID")

        lines = compact_entry_lines(source(), 80)
        self.assertTrue(any(entry.id in line for line in lines))
        lines.close()

    def test_invalid_view_uses_cli_diagnostics(self) -> None:
        result = self.run_cli("list", "-view", "unsupported", expect=2)
        self.assertEqual(result.stdout, "")
        self.assertIn("[오류]", result.stderr)
        self.assertIn("[힌트] python -m budget_app list -help", result.stderr)


if __name__ == "__main__":
    unittest.main()
