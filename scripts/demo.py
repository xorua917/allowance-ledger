"""Run the actual CLI against a disposable ledger, optionally pausing at each step."""
from __future__ import annotations

import argparse
from collections.abc import Iterator
from contextlib import contextmanager
import csv
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

PROJECT = Path(__file__).resolve().parents[1]
FILES = {"transactions.jsonl", "categories.jsonl", "budgets.jsonl", "recurring.jsonl"}
HEADER = "date,type,category,amount,memo,tags"
MONTH = "2026-01"
STEPS = 22


class DemoFailure(Exception):
    """A real command or a postcondition did not match the scenario."""


def check(condition: bool, message: str) -> None:
    if not condition:
        raise DemoFailure(message)


def extract_id(output: str) -> str:
    match = re.search(r"id=(TX-[0-9a-f]{32})\b", output)
    if not match:
        raise DemoFailure("저장 결과에서 거래 ID를 찾지 못했습니다.")
    return match[1]


class Demo:
    def __init__(self, root: Path, pause: bool) -> None:
        self.root = root
        self.book = root / "연습 장부"
        self.pause = pause
        self.passed = 0

    @contextmanager
    def step(self, title: str) -> Iterator[None]:
        number = self.passed + 1
        print(f"\n[{number:02d}/{STEPS}]  {title}")
        if self.pause:
            input("Enter를 누르면 실행합니다. ")
        yield
        print(f"  PASS  {number:02d} · {title}")
        self.passed = number

    def run(self, *args: str, answers: tuple[str, ...] = (), want: tuple[str, ...] = (),
            code: int = 0) -> str:
        command = [sys.executable, "-m", "budget_app", "-data-dir", self.book.name, *args]
        display = subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)
        print("$", display)
        if answers:
            print("입력  ", " → ".join(value or "(빈 줄)" for value in answers))
        result = subprocess.run(
            command, cwd=self.root, input="".join(value + "\n" for value in answers),
            capture_output=True, encoding="utf-8", timeout=30, check=False,
            env={**os.environ, "PYTHONPATH": str(PROJECT), "PYTHONIOENCODING": "utf-8", "COLUMNS": "44", "PYTHONDONTWRITEBYTECODE": "1"},
        )
        for name, text in (("stdout", result.stdout), ("stderr", result.stderr)):
            if text:
                print(f"[{name}]")
                print(text, end="" if text.endswith("\n") else "\n")
        print(f"[exit {result.returncode}]  예상 {code}")
        check(result.returncode == code, "종료 코드 불일치")
        check("Traceback" not in result.stderr, "스택트레이스 발생")
        if code:
            check("[오류]" in result.stderr and "[힌트]" in result.stderr, "오류 안내 누락")
        else:
            check(not result.stderr, "예상하지 않은 표준 오류 출력")
        output = result.stderr if code else result.stdout
        for keyword in want:
            check(keyword in output, f"누락된 출력 — {keyword}")
        return output

    def snapshot(self) -> dict[str, bytes]:
        return {path.name: path.read_bytes() for path in self.book.glob("*.jsonl")}

    def records(self) -> list[dict[str, object]]:
        with (self.book / "transactions.jsonl").open(encoding="utf-8") as stream:
            return [json.loads(line) for line in stream]

    def setup(self) -> None:
        with self.step("비어 있는 임시 가계부 만들기"):
            self.book.mkdir()
            print(self.book)
            check(not any(self.book.iterdir()), "기존 파일 발견")
        with self.step("첫 조회와 저장 파일 초기화"):
            self.run("list", want=("거래 내역이 없습니다",))
            print(" · ".join(sorted(self.snapshot())))
            check(set(self.snapshot()) == FILES, "초기 파일 구성 오류")
        with self.step("카테고리 등록 및 조회"):
            self.run("category", "add", answers=("교재",), want=("category=교재",))
            self.run("category", "list", want=("- 교재", "- other"))

    def record_month(self) -> tuple[str, str]:
        with self.step("수입 30만 원 기록"):
            income = extract_id(self.run("add", answers=("2026-01-02", "income", "salary", "300000", "용돈", "")))
        with self.step("교재비 6만 원 기록"):
            expense = extract_id(self.run("add", answers=("2026-01-15", "expense", "교재", "60000",
                                                         "파이썬, 실습서", "study,책")))
            check(income != expense, "거래 ID 중복")
        with self.step("최신순으로 두 건 조회"):
            listing = self.run("list", "-limit", "2", want=(income, expense))
            check(listing.index(expense) < listing.index(income), "목록 순서 오류")
        with self.step("기간과 카테고리, 메모, 태그로 교재비 찾기"):
            hit = self.run("search", "-from", "2026-01-01", "-to", "2026-01-31", "-category", "교재",
                           "-type", "expense", "-q", "파이썬", "-tag", "STUDY", want=(expense,))
            check(income not in hit, "필터 밖 거래 노출")
        with self.step("월 예산 5만 원 설정"):
            self.run("budget", "set", "-month", MONTH, "-amount", "50000", want=("50,000원",))
        with self.step("사용률 120%와 초과액 1만 원 확인"):
            self.run("summary", "-month", MONTH, want=("240,000원", "120.0%", "10,000원 초과", "1) 교재"))
        return income, expense

    def edit_month(self, income: str, expense: str) -> None:
        with self.step("실제 ID로 교재비를 4만 5천 원으로 수정"):
            self.run("update", "-id", expense, "-amount", "45000", want=(expense,))
            self.run("search", "-tag", "책", want=(expense, "45,000"))
        with self.step("수입 거래 한 건 삭제"):
            self.run("delete", "-id", income, want=(income,))
            check([r["id"] for r in self.records()] == [expense], "삭제 범위 오류")
        with self.step("사용 중인 카테고리 보호"):
            self.run("category", "remove", answers=("교재",), code=2, want=("사용 중",))
        with self.step("미사용 카테고리 삭제"):
            self.run("category", "remove", answers=("other",), want=("category=other",))
            check("- other" not in self.run("category", "list", want=("교재",)), "삭제되지 않은 카테고리")

    def exchange(self) -> None:
        with self.step("UTF-8 CSV 내보내기와 쉼표 복원"):
            report = self.root / "교재비.csv"
            self.run("export", "-month", MONTH, "-out", report.name, want=("1 records",))
            with report.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.reader(stream))
            check(rows == [HEADER.split(","), ["2026-01-15", "expense", "교재", "45000",
                                               "파이썬, 실습서", "study,책"]], "CSV 왕복 오류")
        with self.step("새로운 용돈 내역 가져오기"):
            incoming = self.root / "입금.csv"
            incoming.write_text(f"{HEADER}\n2026-01-03,income,salary,300000,용돈,monthly\n", encoding="utf-8-sig")
            self.run("import", "-from", incoming.name, want=("imported=1, skipped=0",))
            check(len(self.records()) == 2, "가져온 건수 불일치")
        with self.step("동일 파일을 다시 읽어 중복 방지"):
            before = self.snapshot()
            self.run("import", "-from", incoming.name, want=("imported=0, skipped=1",))
            check(self.snapshot() == before, "같은 파일을 다시 반영했습니다.")
        with self.step("3행 오류 시 전체 배치 거부와 원본 바이트 비교"):
            broken = self.root / "오류.csv"
            broken.write_text(f"{HEADER}\n2026-01-10,expense,food,5000,,\n2026-01-11,expense,food,-10,,\n",
                              encoding="utf-8")
            self.run("import", "-from", broken.name, code=2, want=("CSV 3행", "신규 반영 0건", "양수 정수"))
            check(self.snapshot() == before, "실패한 배치로 원본 변경")
            print("JSONL 4개 모두 바이트 일치")

    def verify(self, expense: str) -> None:
        with self.step("새 프로세스에서 거래, 카테고리, 예산 재조회"):
            self.run("list", want=(expense, "45,000", "300,000"))
            self.run("category", "list", want=("- 교재",))
            self.run("budget", "list", "-month", MONTH, want=("50,000원",))
            self.run("summary", "-month", MONTH, want=("90.0%", "255,000원"))
        with self.step("잘못된 날짜 거부와 종료 코드 확인"):
            self.run("add", answers=("2026-02-29",), want=("날짜 형식",), code=2)
        with self.step("타임스탬프 ZIP의 파일 네 개 대조"):
            self.run("backup", want=("[백업 완료]",))
            archives = list((self.book / "backups").glob("*.zip"))
            check(len(archives) == 1, "백업 파일 수 오류")
            check(bool(re.fullmatch(r"allowance-\d{8}T\d{12}Z\.zip", archives[0].name)), "백업 이름 오류")
            with ZipFile(archives[0]) as bundle:
                check(bundle.testzip() is None, "ZIP 검사 실패")
                check({name: bundle.read(name) for name in bundle.namelist()} == self.snapshot(), "백업 내용 불일치")
        with self.step("31일 반복 규칙을 2월 말일에 한 번만 생성"):
            self.run("recurring", "add", answers=("31", "expense", "rent", "20000", "월세", "fixed"))
            self.run("recurring", "list", want=("매월 31일",))
            for counts in ("generated=1, skipped=0", "generated=0, skipped=1"):
                self.run("recurring", "generate", "-month", "2026-02", want=(counts,))
            check([r["date"] for r in self.records() if r["category"] == "rent"] == ["2026-02-28"], "말일 오류")
        with self.step("같은 거래와 월 요약을 두 가지 출력으로 비교"):
            for view in ("standard", "compact"):
                self.run("list", "-view", view, want=(expense, "45,000", "2026-02-28"))
                self.run("summary", "-month", MONTH, "-view", view, want=("255,000원", "90.0%"))


def main() -> int:
    parser = argparse.ArgumentParser(description="가상 거래로 용돈 기입장의 22단계를 검증합니다.")
    parser.add_argument("--step", action="store_true", help="각 단계 시작 전에 Enter를 기다립니다.")
    args = parser.parse_args()
    print("ALLOWANCE LEDGER  /  22단계 실습  ·  종료하면 연습 장부를 지웁니다.")
    with TemporaryDirectory(prefix="ledger-demo-") as directory:
        demo = Demo(Path(directory), args.step)
        try:
            demo.setup()
            income, expense = demo.record_month()
            demo.edit_month(income, expense)
            demo.exchange()
            demo.verify(expense)
            check(demo.passed == STEPS, "단계 수 불일치")
        except (DemoFailure, OSError, EOFError, ValueError, csv.Error, BadZipFile, subprocess.TimeoutExpired) as exc:
            print(f"FAIL  {demo.passed + 1:02d} · {exc}  /  {demo.passed}단계 통과", file=sys.stderr)
            return 1
    print(f"\nPASS  {demo.passed}/{STEPS}  ·  시연 완료, 임시 장부 정리 완료")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
