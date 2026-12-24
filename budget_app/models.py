"""모델 계층: 데이터의 모양만 정의한다. 파일이나 화면은 모른다."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any, Literal

TxType = Literal["income", "expense"]


@dataclass(frozen=True)
class Transaction:
    """거래 1건. frozen이라 만든 뒤에는 바뀌지 않고, 수정은 새 객체로 교체한다."""

    id: str
    type: TxType
    date: str  # YYYY-MM-DD: 글자 순서가 곧 날짜 순서라 문자열로 비교할 수 있다
    amount: int
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()
    recurring_key: str = ""  # 반복 내역이 만든 거래만 "RC-0001:2024-01" 형태로 가진다

    @property
    def number(self) -> int:
        return int(self.id.split("-")[1])

    @property
    def sort_key(self) -> tuple[str, int]:
        """최신순 기준: 날짜, 같은 날이면 나중에 등록한 거래."""
        return (self.date, self.number)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "tags": list(self.tags)}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> Transaction:
        return cls(
            id=raw["id"],
            type=raw["type"],
            date=raw["date"],
            amount=raw["amount"],
            category=raw["category"],
            memo=raw.get("memo", ""),
            tags=tuple(raw.get("tags", ())),
            recurring_key=raw.get("recurring_key", ""),
        )


@dataclass(frozen=True)
class RecurringRule:
    """매달 반복되는 내역(월급, 월세 등)의 규칙."""

    id: str
    day: int
    type: TxType
    amount: int
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()

    @property
    def number(self) -> int:
        return int(self.id.split("-")[1])

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "tags": list(self.tags)}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> RecurringRule:
        return cls(
            id=raw["id"],
            day=raw["day"],
            type=raw["type"],
            amount=raw["amount"],
            category=raw["category"],
            memo=raw.get("memo", ""),
            tags=tuple(raw.get("tags", ())),
        )


@dataclass(frozen=True)
class TransactionFilter:
    """검색 조건. None인 조건은 검사하지 않고, 나머지는 모두 만족해야 한다(AND)."""

    month: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    category: str | None = None
    type: TxType | None = None
    keyword: str | None = None
    tag: str | None = None

    def matches(self, tx: Transaction) -> bool:
        if self.month and not tx.date.startswith(self.month):
            return False
        if self.date_from and tx.date < self.date_from:
            return False
        if self.date_to and tx.date > self.date_to:
            return False
        if self.category and tx.category != self.category:
            return False
        if self.type and tx.type != self.type:
            return False
        if self.keyword and self.keyword.casefold() not in tx.memo.casefold():
            return False
        if self.tag and self.tag.casefold() not in {t.casefold() for t in tx.tags}:
            return False
        return True


@dataclass(frozen=True)
class MonthlySummary:
    month: str
    count: int
    income: int
    expense: int
    top_expenses: list[tuple[str, int]]
    budget: int | None

    @property
    def balance(self) -> int:
        return self.income - self.expense

    @property
    def usage_percent(self) -> float | None:
        return None if self.budget is None else self.expense / self.budget * 100

    @property
    def over_budget(self) -> int:
        """예산을 넘은 금액. 넘지 않았으면 0."""
        return 0 if self.budget is None else max(0, self.expense - self.budget)


@dataclass(frozen=True)
class ImportResult:
    imported: int
    skipped: int
    reasons: list[str]  # 앞의 몇 건만 담는다
