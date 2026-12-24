"""CLI 계층: 명령을 해석하고, 물어보고, 결과를 출력한다. 계산과 저장은 서비스에 맡긴다."""
from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, NoReturn, TypeVar

from . import formatters
from .decorators import EXIT_OK, handle_errors, log_execution, logger, measure_time, print_error
from .errors import BudgetAppError, ValidationError
from .models import TransactionFilter
from .service import BudgetService
from .validators import (
    parse_amount,
    parse_category_name,
    parse_date,
    parse_day,
    parse_memo,
    parse_month,
    parse_positive_int,
    parse_tags,
    parse_type,
)

T = TypeVar("T")
Args = argparse.Namespace
DEFAULT_DATA_DIR = "data"


# ----- 대화형 입력 -----
def ask(prompt: str, parse: Callable[[str], T]) -> T:
    """올바른 값이 들어올 때까지 다시 묻는다."""
    while True:
        try:
            return parse(input(prompt))
        except BudgetAppError as error:
            print_error(error.message, error.hint)


# ----- 명령 -----
@log_execution
@measure_time
def cmd_add(service: BudgetService, args: Args) -> None:
    def registered_category(text: str) -> str:
        name = parse_category_name(text)
        service.require_category(name)
        return name

    tx = service.add(
        date=ask("날짜(YYYY-MM-DD): ", parse_date),
        type=ask("타입(income/expense): ", parse_type),
        category=ask(f"카테고리({', '.join(service.categories.all())}): ", registered_category),
        amount=ask("금액(양수): ", parse_amount),
        memo=ask("메모(선택): ", parse_memo),
        tags=ask("태그(쉼표로 구분, 없으면 엔터): ", parse_tags),
    )
    print(f"[저장 완료] id={tx.id}")


def show_latest(service: BudgetService, condition: TransactionFilter, limit: int) -> None:
    items, total = service.latest(condition, limit)
    if not items:
        print("데이터 없음")
        return
    print(formatters.transactions_table(items))
    if total > len(items):
        print(f"(전체 {total}건 중 최신 {len(items)}건, 더 보려면 --limit {total})")


@log_execution
@measure_time
def cmd_list(service: BudgetService, args: Args) -> None:
    show_latest(service, TransactionFilter(), parse_positive_int(args.limit, "--limit"))


def period_filter(args: Args, **others: Any) -> TransactionFilter:
    date_from = parse_date(args.date_from) if args.date_from is not None else None
    date_to = parse_date(args.date_to) if args.date_to is not None else None
    if date_from and date_to and date_from > date_to:
        raise ValidationError(
            "시작 날짜가 끝 날짜보다 늦습니다.", "--from에 더 이른 날짜를 입력하세요."
        )
    return TransactionFilter(date_from=date_from, date_to=date_to, **others)


@log_execution
@measure_time
def cmd_search(service: BudgetService, args: Args) -> None:
    category = parse_category_name(args.category) if args.category is not None else None
    if category:
        service.require_category(category)
    condition = period_filter(
        args,
        category=category,
        type=parse_type(args.type) if args.type is not None else None,
        keyword=args.q,
        tag=args.tag,
    )
    show_latest(service, condition, parse_positive_int(args.limit, "--limit"))


@log_execution
@measure_time
def cmd_summary(service: BudgetService, args: Args) -> None:
    top = parse_positive_int(args.top, "--top")
    print(formatters.summary_text(service.summary(parse_month(args.month), top), top))


@log_execution
@measure_time
def cmd_update(service: BudgetService, args: Args) -> None:
    parsers: dict[str, Callable[[str], Any]] = {
        "date": parse_date,
        "type": parse_type,
        "category": parse_category_name,
        "amount": parse_amount,
        "memo": parse_memo,
        "tags": parse_tags,
    }
    changes = {
        name: parse(getattr(args, name))
        for name, parse in parsers.items()
        if getattr(args, name) is not None
    }
    tx = service.update(args.id, changes)
    print(f"[수정 완료] id={tx.id}")
    print(formatters.transactions_table([tx]))


@log_execution
@measure_time
def cmd_delete(service: BudgetService, args: Args) -> None:
    service.delete(args.id)
    print(f"[삭제 완료] id={args.id}")


@log_execution
@measure_time
def cmd_budget_set(service: BudgetService, args: Args) -> None:
    month, amount = parse_month(args.month), parse_amount(args.amount)
    service.budgets.set(month, amount)
    print(f"[저장 완료] {month} 예산 {amount:,}원")


@log_execution
@measure_time
def cmd_budget_show(service: BudgetService, args: Args) -> None:
    budgets = service.budgets.all()
    if args.month is not None:
        month = parse_month(args.month)
        budgets = {month: budgets[month]} if month in budgets else {}
    if not budgets:
        print("데이터 없음")
    for month, amount in budgets.items():
        print(f"{month} 예산 {amount:,}원")


@log_execution
@measure_time
def cmd_category_add(service: BudgetService, args: Args) -> None:
    name = (
        ask("카테고리명: ", parse_category_name)
        if args.name is None
        else parse_category_name(args.name)
    )
    service.add_category(name)
    print(f"[저장 완료] category={name}")


@log_execution
@measure_time
def cmd_category_list(service: BudgetService, args: Args) -> None:
    for name in service.categories.all():
        print(f"- {name}")


@log_execution
@measure_time
def cmd_category_remove(service: BudgetService, args: Args) -> None:
    name = parse_category_name(args.name)
    replacement = parse_category_name(args.replace_with) if args.replace_with is not None else None
    moved = service.remove_category(name, replacement)
    print(f"[삭제 완료] category={name}" + (f" ({moved}건을 {replacement}로 이동)" if moved else ""))


@log_execution
@measure_time
def cmd_import(service: BudgetService, args: Args) -> None:
    result = service.import_csv(Path(args.source))
    print(f"[완료] imported={result.imported}, skipped={result.skipped}")
    for reason in result.reasons:
        print(f"  - {reason}")
    if result.skipped > len(result.reasons):
        print(f"  - 그 밖에 {result.skipped - len(result.reasons)}건")


@log_execution
@measure_time
def cmd_export(service: BudgetService, args: Args) -> None:
    month = parse_month(args.month) if args.month is not None else None
    count = service.export_csv(Path(args.out), period_filter(args, month=month))
    print(f"[완료] {args.out} ({count} records)")


@log_execution
@measure_time
def cmd_recurring_add(service: BudgetService, args: Args) -> None:
    rule = service.add_recurring(
        day=parse_day(args.day),
        type=parse_type(args.type),
        category=parse_category_name(args.category),
        amount=parse_amount(args.amount),
        memo=parse_memo(args.memo),
        tags=parse_tags(args.tags),
    )
    print(f"[저장 완료] id={rule.id}")


@log_execution
@measure_time
def cmd_recurring_list(service: BudgetService, args: Args) -> None:
    rules = service.recurring.all()
    print(formatters.recurring_table(rules) if rules else "데이터 없음")


@log_execution
@measure_time
def cmd_recurring_remove(service: BudgetService, args: Args) -> None:
    service.remove_recurring(args.id)
    print(f"[삭제 완료] id={args.id}")


@log_execution
@measure_time
def cmd_recurring_apply(service: BudgetService, args: Args) -> None:
    created, skipped = service.apply_recurring(parse_month(args.month))
    print(f"[완료] created={len(created)}, skipped={skipped}")
    if created:
        print(formatters.transactions_table(created))


@log_execution
@measure_time
def cmd_backup(service: BudgetService, args: Args) -> None:
    print(f"[백업 완료] {service.backup()}")


# ----- 명령 해석 -----
class Parser(argparse.ArgumentParser):
    """잘못된 명령도 다른 오류와 같은 '원인 + 힌트' 모양으로 알려 준다."""

    def error(self, message: str) -> NoReturn:
        print_error(f"명령 형식이 올바르지 않습니다: {message}", f"사용법: {self.prog} --help")
        self.exit(2)


def build_parser() -> Parser:
    # 공통 옵션을 모든 명령에 붙여, 명령의 앞뒤 어디에 써도 되게 한다.
    # SUPPRESS가 없으면 하위 명령의 기본값이 앞에 쓴 값을 덮어쓴다.
    common = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    common.add_argument("--data-dir", metavar="DIR", help=f"저장 폴더 (기본: ./{DEFAULT_DATA_DIR})")
    common.add_argument("--verbose", action="store_true", help="실행 로그와 걸린 시간을 화면에 표시")

    parser = Parser(
        prog="python -m budget_app", description="나만의 용돈 기입장", parents=[common], allow_abbrev=False
    )
    root = parser.add_subparsers(dest="command", metavar="<command>", required=True)

    def command(group: Any, name: str, help: str, run: Callable[..., None] | None = None) -> Parser:
        sub: Parser = group.add_parser(
            name, help=help, description=help, parents=[common], allow_abbrev=False
        )
        if run:
            sub.set_defaults(run=run)
        return sub

    def group(name: str, help: str) -> Any:
        return command(root, name, help).add_subparsers(
            dest="action", metavar="<action>", required=True
        )

    command(root, "add", "거래 추가 (대화형)", cmd_add)

    sub = command(root, "list", "거래 목록 (최신순)", cmd_list)
    sub.add_argument("--limit", default="20", metavar="N", help="보여 줄 건수 (기본: 20)")

    sub = command(root, "search", "거래 검색 (최신순, 조건은 모두 만족)", cmd_search)
    add_period(sub)
    sub.add_argument("--category", help="카테고리")
    sub.add_argument("--type", metavar="TYPE", help="income 또는 expense")
    sub.add_argument("--q", metavar="KEYWORD", help="메모에 포함된 글자")
    sub.add_argument("--tag", help="태그 이름")
    sub.add_argument("--limit", default="50", metavar="N", help="보여 줄 건수 (기본: 50)")

    sub = command(root, "summary", "월별 요약", cmd_summary)
    sub.add_argument("--month", required=True, metavar="YYYY-MM")
    sub.add_argument("--top", default="5", metavar="N", help="지출 상위 카테고리 수 (기본: 5)")

    sub = command(root, "update", "거래 수정 (옵션 방식, 적은 항목만 바뀜)", cmd_update)
    sub.add_argument("--id", required=True, help="예: TX-000001")
    sub.add_argument("--date", metavar="YYYY-MM-DD")
    sub.add_argument("--type", metavar="TYPE", help="income 또는 expense")
    sub.add_argument("--category")
    sub.add_argument("--amount", metavar="N")
    sub.add_argument("--memo", help='지우려면 --memo ""')
    sub.add_argument("--tags", help='쉼표로 구분, 지우려면 --tags ""')

    sub = command(root, "delete", "거래 삭제", cmd_delete)
    sub.add_argument("--id", required=True, help="예: TX-000001")

    budget = group("budget", "예산 설정/조회")
    sub = command(budget, "set", "월 예산 저장", cmd_budget_set)
    sub.add_argument("--month", required=True, metavar="YYYY-MM")
    sub.add_argument("--amount", required=True, metavar="N")
    sub = command(budget, "show", "저장된 예산 조회", cmd_budget_show)
    sub.add_argument("--month", metavar="YYYY-MM", help="생략하면 전체")

    category = group("category", "카테고리 관리")
    sub = command(category, "add", "카테고리 추가", cmd_category_add)
    sub.add_argument("name", nargs="?", help="생략하면 대화형으로 입력")
    command(category, "list", "카테고리 목록", cmd_category_list)
    sub = command(category, "remove", "카테고리 삭제 (사용 중이면 막음)", cmd_category_remove)
    sub.add_argument("name")
    sub.add_argument("--replace-with", metavar="NAME", help="내역을 옮길 대체 카테고리")

    sub = command(root, "import", "CSV 가져오기", cmd_import)
    sub.add_argument("--from", dest="source", required=True, metavar="CSV")

    sub = command(root, "export", "CSV 내보내기 (기간 조건 필수)", cmd_export)
    sub.add_argument("--out", required=True, metavar="CSV", help="이미 있으면 덮어씀")
    sub.add_argument("--month", metavar="YYYY-MM")
    add_period(sub)

    recurring = group("recurring", "반복 내역 관리")
    sub = command(recurring, "add", "반복 내역 등록", cmd_recurring_add)
    sub.add_argument("--day", required=True, metavar="1-31", help="그 날이 없는 달은 말일")
    sub.add_argument("--type", required=True, metavar="TYPE", help="income 또는 expense")
    sub.add_argument("--category", required=True)
    sub.add_argument("--amount", required=True, metavar="N")
    sub.add_argument("--memo", default="")
    sub.add_argument("--tags", default="", help="쉼표로 구분")
    command(recurring, "list", "반복 내역 목록", cmd_recurring_list)
    sub = command(recurring, "remove", "반복 내역 삭제", cmd_recurring_remove)
    sub.add_argument("--id", required=True, help="예: RC-0001")
    sub = command(recurring, "apply", "그 달의 거래 자동 생성", cmd_recurring_apply)
    sub.add_argument("--month", required=True, metavar="YYYY-MM")

    command(root, "backup", "모든 저장 파일을 zip으로 백업", cmd_backup)
    return parser


def add_period(parser: Parser) -> None:
    parser.add_argument("--from", dest="date_from", metavar="YYYY-MM-DD", help="시작 날짜(포함)")
    parser.add_argument("--to", dest="date_to", metavar="YYYY-MM-DD", help="끝 날짜(포함)")


# ----- 실행 -----
def setup_logging(data_dir: Path, verbose: bool) -> None:
    close_logging()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    handlers: list[logging.Handler] = [
        logging.FileHandler(data_dir / "app.log", encoding="utf-8")
    ]
    if verbose:
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)


def close_logging() -> None:
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


@handle_errors
def run(args: Args) -> int:
    data_dir = Path(getattr(args, "data_dir", DEFAULT_DATA_DIR)).expanduser()
    data_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(data_dir, getattr(args, "verbose", False))
    service = BudgetService(data_dir)
    if service.categories.ensure_defaults():
        names = ", ".join(service.categories.all())
        print(f"[안내] 기본 카테고리를 만들었습니다: {names}", file=sys.stderr)
    args.run(service, args)
    sys.stdout.flush()  # 닫힌 파이프 오류를 여기서 드러내 handle_errors가 처리하게 한다
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    finally:
        close_logging()
