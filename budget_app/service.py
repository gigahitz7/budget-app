"""서비스 계층: 가계부의 규칙. 화면(input/print)도 파일 형식도 모른다."""
from __future__ import annotations

import calendar
import heapq
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from .csv_io import read_rows, write_rows
from .errors import ConflictError, NotFoundError, ValidationError
from .models import (
    ImportResult,
    MonthlySummary,
    RecurringRule,
    Transaction,
    TransactionFilter,
    TxType,
)
from .repositories import (
    BudgetStore,
    CategoryStore,
    RecurringStore,
    SequenceStore,
    TransactionRepository,
)
from .validators import (
    parse_amount,
    parse_category_name,
    parse_date,
    parse_memo,
    parse_tags,
    parse_type,
)

MAX_REASONS = 10


class BudgetService:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.transactions = TransactionRepository(data_dir)
        self.categories = CategoryStore(data_dir)
        self.budgets = BudgetStore(data_dir)
        self.recurring = RecurringStore(data_dir)
        self.sequences = SequenceStore(data_dir)

    # ----- 거래 -----
    def add(
        self,
        *,
        date: str,
        type: TxType,
        category: str,
        amount: int,
        memo: str = "",
        tags: tuple[str, ...] = (),
    ) -> Transaction:
        self.require_category(category)
        number = self.sequences.last("TX", self.transactions.stream()) + 1
        tx = Transaction(_tx_id(number), type, date, amount, category, memo, tags)
        self.transactions.add(tx)
        self.sequences.record("TX", number)
        return tx

    def find(self, condition: TransactionFilter) -> Iterator[Transaction]:
        """조건에 맞는 거래만 흘려보내는 제너레이터."""
        return (tx for tx in self.transactions.stream() if condition.matches(tx))

    def latest(self, condition: TransactionFilter, limit: int) -> tuple[list[Transaction], int]:
        """(최신 limit건, 조건에 맞는 전체 건수).

        heapq.nlargest는 흘러오는 거래 중 상위 limit건만 들고 있다. 전체를 리스트로 만들어
        정렬하지 않으므로, 거래가 100만 건이어도 메모리에는 limit건만 남는다.
        """
        total = 0

        def counted() -> Iterator[Transaction]:
            nonlocal total
            for tx in self.find(condition):
                total += 1
                yield tx

        items = heapq.nlargest(limit, counted(), key=lambda tx: tx.sort_key)
        return items, total

    def update(self, tx_id: str, changes: dict[str, Any]) -> Transaction:
        if not changes:
            raise ValidationError(
                "수정할 항목이 없습니다.", "예: update --id TX-000001 --amount 12000"
            )
        if "category" in changes:
            self.require_category(changes["category"])
        updated = replace(self.transactions.get(tx_id), **changes)
        self.transactions.replace(updated)
        return updated

    def delete(self, tx_id: str) -> None:
        self.sequences.record("TX", self.sequences.last("TX", self.transactions.stream()))
        self.transactions.delete(tx_id)

    # ----- 요약과 예산 -----
    def summary(self, month: str, top: int) -> MonthlySummary:
        """한 번 흘려보내며 합계만 쌓는다."""
        count = income = expense = 0
        by_category: Counter[str] = Counter()
        for tx in self.find(TransactionFilter(month=month)):
            count += 1
            if tx.type == "income":
                income += tx.amount
            else:
                expense += tx.amount
                by_category[tx.category] += tx.amount
        return MonthlySummary(
            month=month,
            count=count,
            income=income,
            expense=expense,
            top_expenses=by_category.most_common(top),
            budget=self.budgets.all().get(month),
        )

    # ----- 카테고리 -----
    def require_category(self, name: str) -> None:
        names = self.categories.all()
        if name not in names:
            raise NotFoundError(
                f"등록되지 않은 카테고리입니다: {name}",
                f"등록된 카테고리: {', '.join(names)} / 추가: category add {name}",
            )

    def add_category(self, name: str) -> None:
        names = self.categories.all()
        if name in names:
            raise ConflictError(f"이미 있는 카테고리입니다: {name}", "category list로 확인하세요.")
        self.categories.save([*names, name])

    def remove_category(self, name: str, replacement: str | None = None) -> int:
        """삭제하고, 대체 카테고리로 옮긴 내역 수를 돌려준다."""
        self.require_category(name)
        if replacement is not None:
            self.require_category(replacement)
            if replacement == name:
                raise ValidationError(
                    "삭제할 카테고리와 대체 카테고리가 같습니다.", "다른 카테고리를 지정하세요."
                )
        names = self.categories.all()
        if len(names) == 1:
            raise ConflictError(
                "마지막 남은 카테고리는 삭제할 수 없습니다.", "다른 카테고리를 먼저 추가하세요."
            )
        used = sum(1 for _ in self.find(TransactionFilter(category=name)))
        rules = self.recurring.all()
        used_rules = sum(rule.category == name for rule in rules)
        if used + used_rules and replacement is None:
            raise ConflictError(
                f"사용 중인 카테고리라 삭제할 수 없습니다: {name} "
                f"(거래 {used}건, 반복 내역 {used_rules}건)",
                f"내역을 옮기며 삭제하려면: category remove {name} --replace-with <카테고리>",
            )
        # 내역을 먼저 옮기고 이름을 나중에 지운다. 중간에 멈춰도 없는 카테고리를 쓰는 거래는 없다.
        if used and replacement:
            self.transactions.rewrite(
                replace(tx, category=replacement) if tx.category == name else tx
                for tx in self.transactions.stream()
            )
        if used_rules and replacement:
            self.recurring.save(
                replace(rule, category=replacement) if rule.category == name else rule
                for rule in rules
            )
        self.categories.save(n for n in names if n != name)
        return used + used_rules

    # ----- 가져오기/내보내기 -----
    def import_csv(self, path: Path) -> ImportResult:
        """올바른 행만 등록하고 잘못된 행은 이유와 함께 건너뛴다."""
        known = set(self.categories.all())
        first = self.sequences.last("TX", self.transactions.stream()) + 1
        imported = skipped = 0
        reasons: list[str] = []

        def parsed() -> Iterator[Transaction]:
            nonlocal imported, skipped
            for line_no, row in read_rows(path):
                try:
                    category = parse_category_name(row["category"])
                    if category not in known:
                        raise ValidationError(f"등록되지 않은 카테고리입니다: {category}", "")
                    tx = Transaction(
                        id=_tx_id(first + imported),
                        type=parse_type(row["type"]),
                        date=parse_date(row["date"]),
                        amount=parse_amount(row["amount"]),
                        category=category,
                        memo=parse_memo(row["memo"]),
                        tags=parse_tags(row["tags"]),
                    )
                except ValidationError as error:
                    skipped += 1
                    if len(reasons) < MAX_REASONS:
                        reasons.append(f"{line_no}번째 줄: {error.message}")
                    continue
                imported += 1
                yield tx

        self.transactions.add_many(parsed())
        if imported:
            self.sequences.record("TX", first + imported - 1)
        return ImportResult(imported, skipped, reasons)

    def export_csv(self, path: Path, condition: TransactionFilter) -> int:
        if not (condition.month or condition.date_from or condition.date_to):
            raise ValidationError(
                "내보낼 기간이 없습니다.",
                "--month YYYY-MM 또는 --from YYYY-MM-DD --to YYYY-MM-DD를 지정하세요.",
            )
        if path.resolve().parent == self.data_dir.resolve() and path.suffix != ".csv":
            raise ValidationError(
                f"데이터 파일을 덮어쓸 수 있어 내보내지 않았습니다: {path}",
                "파일 이름을 .csv로 끝내거나 다른 폴더를 지정하세요.",
            )
        return write_rows(path, self.find(condition))

    # ----- 보너스: 반복 내역과 백업 -----
    def add_recurring(
        self,
        *,
        day: int,
        type: TxType,
        category: str,
        amount: int,
        memo: str = "",
        tags: tuple[str, ...] = (),
    ) -> RecurringRule:
        self.require_category(category)
        rules = self.recurring.all()
        number = self.sequences.last("RC", rules) + 1
        rule = RecurringRule(f"RC-{number:04d}", day, type, amount, category, memo, tags)
        self.recurring.save([*rules, rule])
        self.sequences.record("RC", number)
        return rule

    def remove_recurring(self, rule_id: str) -> None:
        rules = self.recurring.all()
        remaining = [rule for rule in rules if rule.id != rule_id]
        if len(remaining) == len(rules):
            raise NotFoundError(
                f"없는 데이터입니다: id={rule_id}", "recurring list 명령으로 id를 확인하세요."
            )
        self.sequences.record("RC", self.sequences.last("RC", rules))
        self.recurring.save(remaining)

    def apply_recurring(self, month: str) -> tuple[list[Transaction], int]:
        """그 달의 거래를 만든다. (새로 만든 거래, 이미 있어 건너뛴 수)

        거래마다 recurring_key를 남겨 두므로 같은 달에 여러 번 실행해도 중복되지 않는다.
        """
        existing = {tx.recurring_key for tx in self.transactions.stream() if tx.recurring_key}
        number = self.sequences.last("TX", self.transactions.stream())
        year, month_no = map(int, month.split("-"))
        last_day = calendar.monthrange(year, month_no)[1]
        created: list[Transaction] = []
        skipped = 0
        for rule in self.recurring.all():
            key = f"{rule.id}:{month}"
            if key in existing:
                skipped += 1
                continue
            number += 1
            created.append(
                Transaction(
                    id=_tx_id(number),
                    type=rule.type,
                    date=f"{month}-{min(rule.day, last_day):02d}",  # 31일 규칙은 2월엔 말일로
                    amount=rule.amount,
                    category=rule.category,
                    memo=rule.memo,
                    tags=rule.tags,
                    recurring_key=key,
                )
            )
        if created:
            self.transactions.add_many(created)
            self.sequences.record("TX", number)
        return created, skipped

    def backup(self) -> Path:
        """모든 저장 파일을 타임스탬프가 붙은 zip 하나로 묶는다."""
        folder = self.data_dir / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"backup_{datetime.now():%Y%m%d_%H%M%S_%f}.zip"
        with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(self.data_dir.glob("*.jsonl")):
                archive.write(path, path.name)
        return target


def _tx_id(number: int) -> str:
    return f"TX-{number:06d}"
