from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable
from contextlib import closing
import csv
from functools import wraps
from pathlib import Path
from shutil import get_terminal_size
import sqlite3
import sys
from typing import NoReturn, ParamSpec
from uuid import uuid4

from .models import (
    DateRange, EntryType, LedgerError, RecurringRule, Transaction, TransactionPatch, category_name,
    parse_day, parse_month, parse_tags, parse_type, positive_integer, transaction_id,
)
from .reporting import compact_entry_lines, compact_summary_lines, summary_lines, table_lines
from .service import BudgetService
from .storage import LedgerStore


Arguments = argparse.Namespace
Handler = Callable[[BudgetService, Arguments], None]
Parameters = ParamSpec("Parameters")


class LedgerParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise LedgerError(f"명령 또는 옵션을 확인하세요 ({message}).", f"{self.prog} -help")


def report_error(message: str, hint: str) -> None:
    print(f"[오류] {message}", file=sys.stderr)
    print(f"[힌트] {hint}", file=sys.stderr)


def cli_errors(function: Callable[Parameters, int]) -> Callable[Parameters, int]:
    """Give CLI entry points a shared error message, hint, and exit status."""

    @wraps(function)
    def call(*args: Parameters.args, **kwargs: Parameters.kwargs) -> int:
        try:
            return function(*args, **kwargs)
        except LedgerError as exc:
            report_error(str(exc), exc.hint)
        except EOFError:
            report_error("필요한 입력을 다 받기 전에 입력이 끝났습니다.", "명령을 다시 실행하고 각 질문에 답하세요.")
        except KeyboardInterrupt:
            print("\n[중단] 현재 명령을 취소했습니다.", file=sys.stderr)
            return 130
        except (csv.Error, UnicodeError) as exc:
            report_error(f"파일 내용을 처리할 수 없습니다: {exc}", "UTF-8 인코딩과 CSV 헤더·따옴표를 확인하세요.")
        except (OSError, sqlite3.Error) as exc:
            report_error(f"파일 작업을 완료하지 못했습니다: {exc}", "파일 경로, 쓰기 권한 및 남은 저장 공간을 확인하세요.")
        return 2

    return call


def show(lines: Iterable[str]) -> None:
    for line in lines:
        print(line)


def show_entries(entries: Iterable[Transaction], view: str) -> None:
    if view == "compact":
        show(compact_entry_lines(entries, get_terminal_size().columns))
    else:
        show(table_lines(entries))


def ask_details() -> tuple[EntryType, str, int, str, tuple[str, ...]]:
    kind = parse_type(input("타입(income/expense): "))
    category = category_name(input("카테고리: "))
    amount = positive_integer(input("금액(양수 정수): "), "금액")
    memo = input("메모(선택): ")
    tags = parse_tags(input("태그(쉼표로 구분, 선택): "))
    return kind, category, amount, memo, tags


def add(service: BudgetService, args: Arguments) -> None:
    day = parse_day(input("날짜(YYYY-MM-DD): "))
    kind, category, amount, memo, tags = ask_details()
    identifier = transaction_id()
    service.add(Transaction(identifier, day, kind, amount, category, memo, tags))
    print(f"[저장 완료] id={identifier}")


def list_entries(service: BudgetService, args: Arguments) -> None:
    limit = positive_integer(args.limit, "조회 건수")
    if limit > sys.maxsize:
        raise LedgerError("조회 건수가 너무 큽니다.", f"1부터 {sys.maxsize} 사이로 지정하세요.")
    with closing(service.entries(limit=limit)) as entries:
        show_entries(entries, args.view)


def search(service: BudgetService, args: Arguments) -> None:
    period = DateRange(parse_day(args.start) if args.start is not None else None,
                       parse_day(args.end) if args.end is not None else None)
    category = category_name(args.category) if args.category is not None else None
    kind = parse_type(args.type) if args.type is not None else None
    with closing(service.entries(period=period, category=category, kind=kind, keyword=args.q, tag=args.tag)) as entries:
        show_entries(entries, args.view)


def update(service: BudgetService, args: Arguments) -> None:
    changes: TransactionPatch = {}
    if args.date is not None:
        changes["date"] = parse_day(args.date)
    if args.type is not None:
        changes["type"] = parse_type(args.type)
    if args.category is not None:
        changes["category"] = category_name(args.category)
    if args.amount is not None:
        changes["amount"] = positive_integer(args.amount, "금액")
    if args.memo is not None:
        changes["memo"] = args.memo
    if args.tags is not None:
        changes["tags"] = parse_tags(args.tags)
    service.update(args.id, changes)
    print(f"[수정 완료] id={args.id}")


def delete(service: BudgetService, args: Arguments) -> None:
    service.delete(args.id)
    print(f"[삭제 완료] id={args.id}")


def summary(service: BudgetService, args: Arguments) -> None:
    month = parse_month(args.month)
    totals = service.summary(month, positive_integer(args.top, "TOP 건수"))
    if args.view == "compact":
        show(compact_summary_lines(month, totals, get_terminal_size().columns))
    else:
        show(summary_lines(month, totals))


def set_budget(service: BudgetService, args: Arguments) -> None:
    month, amount = parse_month(args.month), positive_integer(args.amount, "예산")
    service.set_budget(month, amount)
    print(f"[저장 완료] {month} 예산 {amount:,}원")


def list_budgets(service: BudgetService, args: Arguments) -> None:
    month = parse_month(args.month) if args.month is not None else None
    budgets = service.budgets()
    selected = [(key, value) for key, value in sorted(budgets.items()) if month is None or key == month]
    if not selected:
        print("설정된 예산이 없습니다.")
    for key, value in selected:
        print(f"{key} | {value:,}원")


def add_category(service: BudgetService, args: Arguments) -> None:
    name = category_name(input("카테고리명: "))
    service.add_category(name)
    print(f"[저장 완료] category={name}")


def list_categories(service: BudgetService, args: Arguments) -> None:
    names = service.categories()
    if names:
        show(f"- {name}" for name in names)
    else:
        print("등록된 카테고리가 없습니다. category add로 먼저 등록하세요.")


def remove_category(service: BudgetService, args: Arguments) -> None:
    name = category_name(input("삭제할 카테고리명: "))
    service.remove_category(name)
    print(f"[삭제 완료] category={name}")


def import_file(service: BudgetService, args: Arguments) -> None:
    added, skipped = service.import_file(args.source)
    print(f"[완료] imported={added}, skipped={skipped}")


def export_file(service: BudgetService, args: Arguments) -> None:
    if args.month is not None and args.start is None and args.end is None:
        period = DateRange.month(args.month)
    elif args.month is None and args.start is not None and args.end is not None:
        period = DateRange(parse_day(args.start), parse_day(args.end))
    else:
        raise LedgerError("내보낼 기간을 하나 지정하세요.", "-month YYYY-MM 또는 -from YYYY-MM-DD -to YYYY-MM-DD")
    count = service.export_file(args.out, period)
    print(f"[완료] {args.out} ({count} records)")


def backup(service: BudgetService, args: Arguments) -> None:
    print(f"[백업 완료] {service.backup()}")


def add_rule(service: BudgetService, args: Arguments) -> None:
    day = positive_integer(input("매월 반복일(1~31): "), "반복일")
    if day > 31:
        raise LedgerError("반복일은 31 이하여야 합니다.", "1부터 31 사이의 정수를 입력하세요.")
    kind, category, amount, memo, tags = ask_details()
    rule = RecurringRule(f"RR-{uuid4().hex}", day, kind, amount, category, memo, tags)
    service.add_rule(rule)
    print(f"[반복 규칙 저장] id={rule.id}")


def list_rules(service: BudgetService, args: Arguments) -> None:
    rules = service.rules()
    if not rules:
        print("등록된 반복 규칙이 없습니다.")
    for rule in rules:
        print(f"{rule.id} | 매월 {rule.day}일 | {rule.type} | {rule.category} | {rule.amount:,}원")


def generate_rules(service: BudgetService, args: Arguments) -> None:
    month = parse_month(args.month)
    added, skipped = service.generate(month)
    print(f"[반복 거래 완료] {month} generated={added}, skipped={skipped}")


def option(parser: LedgerParser, name: str, **settings) -> None:
    parser.add_argument(f"-{name}", f"--{name}", **settings)


def common_options(parser: LedgerParser) -> None:
    parser.add_argument("-help", "--help", "-h", action="help", help="명령 사용법을 표시합니다.")
    option(parser, "data-dir", type=Path, default=argparse.SUPPRESS, help="저장 폴더 (기본: ./data)")


def commands(parser: LedgerParser, name: str) -> argparse._SubParsersAction[LedgerParser]:
    return parser.add_subparsers(dest=name, required=True)


def command(group: argparse._SubParsersAction[LedgerParser], name: str, description: str,
            handler: Handler | None = None) -> LedgerParser:
    parser = group.add_parser(name, description=description, help=description, add_help=False, allow_abbrev=False)
    common_options(parser)
    if handler is not None:
        parser.set_defaults(handler=handler)
    return parser


def parser_for_ledger() -> LedgerParser:
    parser = LedgerParser(prog="python -m budget_app", description="용돈 기입장", add_help=False, allow_abbrev=False)
    common_options(parser)
    root = commands(parser, "command")
    command(root, "add", "수입 또는 지출 추가", add)
    listing = command(root, "list", "최신순 거래 목록", list_entries)
    option(listing, "limit", default="20", metavar="N", help="조회 건수 (기본: 20)")
    finder = command(root, "search", "기간·카테고리·타입·메모·태그 검색", search)
    option(finder, "from", dest="start", metavar="YYYY-MM-DD")
    option(finder, "to", dest="end", metavar="YYYY-MM-DD")
    for name in ("category", "type", "q", "tag"):
        option(finder, name)
    editor = command(root, "update", "ID로 거래 수정", update)
    option(editor, "id", required=True)
    for name in ("date", "type", "category", "amount", "memo", "tags"):
        option(editor, name)
    remover = command(root, "delete", "ID로 거래 삭제", delete)
    option(remover, "id", required=True)
    report = command(root, "summary", "월별 수입·지출·잔액과 예산", summary)
    option(report, "month", required=True, metavar="YYYY-MM")
    option(report, "top", default="3", metavar="N", help="지출 카테고리 건수 (기본: 3)")
    for display in (listing, finder, report):
        option(display, "view", choices=("standard", "compact"), default="standard",
               help="출력 보기 (기본: standard)")
    budgets = commands(command(root, "budget", "월 예산 관리"), "budget_action")
    setter = command(budgets, "set", "월 예산 설정", set_budget)
    option(setter, "month", required=True, metavar="YYYY-MM")
    option(setter, "amount", required=True, metavar="AMOUNT")
    values = command(budgets, "list", "예산 조회", list_budgets)
    option(values, "month", metavar="YYYY-MM")
    categories = commands(command(root, "category", "카테고리 관리"), "category_action")
    command(categories, "add", "카테고리 등록", add_category)
    command(categories, "list", "카테고리 목록", list_categories)
    command(categories, "remove", "카테고리 삭제", remove_category)
    importer = command(root, "import", "UTF-8 CSV에서 거래 가져오기", import_file)
    option(importer, "from", dest="source", type=Path, required=True, metavar="CSV")
    exporter = command(root, "export", "지정 기간의 거래를 UTF-8 CSV로 저장", export_file)
    option(exporter, "out", type=Path, required=True, metavar="CSV")
    option(exporter, "month", metavar="YYYY-MM")
    option(exporter, "from", dest="start", metavar="YYYY-MM-DD")
    option(exporter, "to", dest="end", metavar="YYYY-MM-DD")
    command(root, "backup", "데이터 ZIP 백업", backup)
    recurring = commands(command(root, "recurring", "반복 거래 규칙"), "recurring_action")
    command(recurring, "add", "반복 규칙 등록", add_rule)
    command(recurring, "list", "반복 규칙 목록", list_rules)
    generator = command(recurring, "generate", "대상 월의 반복 거래 생성", generate_rules)
    option(generator, "month", required=True, metavar="YYYY-MM")
    return parser


@cli_errors
def main(argv: list[str] | None = None) -> int:
    args = parser_for_ledger().parse_args(argv)
    store = LedgerStore(getattr(args, "data_dir", Path("data")))
    args.handler(BudgetService(store), args)
    return 0
