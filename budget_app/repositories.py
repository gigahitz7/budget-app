"""저장소 계층: 어떤 데이터를 어느 파일에 두는지만 책임진다."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from itertools import chain
from pathlib import Path
from typing import Any, TypeVar

from .errors import NotFoundError
from .models import RecurringRule, Transaction
from .storage import append_jsonl, corrupted, read_jsonl, write_jsonl

DEFAULT_CATEGORIES = ("food", "transport", "rent", "shopping", "salary", "etc")

T = TypeVar("T", Transaction, RecurringRule)


def _stream_models(path: Path, model: type[T]) -> Iterator[T]:
    for line_no, raw in read_jsonl(path):
        try:
            item = model.from_dict(raw)
            item.number  # id 형식까지 확인
            if type(item.amount) is not int:
                raise TypeError("amount")
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            raise corrupted(path, line_no) from None
        yield item


class TransactionRepository:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "transactions.jsonl"

    def stream(self) -> Iterator[Transaction]:
        """거래를 파일 순서대로 한 건씩 내보낸다. 모든 조회가 여기서 시작한다."""
        yield from _stream_models(self.path, Transaction)

    def add(self, tx: Transaction) -> None:
        append_jsonl(self.path, tx.to_dict())

    def rewrite(self, transactions: Iterable[Transaction]) -> None:
        write_jsonl(self.path, (tx.to_dict() for tx in transactions))

    def add_many(self, new: Iterable[Transaction]) -> None:
        """여러 건을 한꺼번에 추가한다. 도중에 실패하면 한 건도 추가되지 않는다."""
        self.rewrite(chain(self.stream(), new))

    def get(self, tx_id: str) -> Transaction:
        for tx in self.stream():
            if tx.id == tx_id:
                return tx
        raise self._not_found(tx_id)

    def replace(self, updated: Transaction) -> None:
        self.rewrite(updated if tx.id == updated.id else tx for tx in self.stream())

    def delete(self, tx_id: str) -> None:
        self.rewrite(self._without(tx_id))

    def _without(self, tx_id: str) -> Iterator[Transaction]:
        found = False
        for tx in self.stream():
            if tx.id == tx_id:
                found = True
            else:
                yield tx
        if not found:  # 여기서 멈추면 원자적 쓰기가 취소되어 원본이 그대로 남는다
            raise self._not_found(tx_id)

    @staticmethod
    def _not_found(tx_id: str) -> NotFoundError:
        return NotFoundError(f"없는 데이터입니다: id={tx_id}", "list 명령으로 id를 확인하세요.")


class CategoryStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "categories.jsonl"

    def all(self) -> list[str]:
        names: list[str] = []
        for line_no, raw in read_jsonl(self.path):
            if not isinstance(raw.get("name"), str):
                raise corrupted(self.path, line_no)
            names.append(raw["name"])
        return names

    def save(self, names: Iterable[str]) -> None:
        write_jsonl(self.path, ({"name": name} for name in names))

    def ensure_defaults(self) -> bool:
        """비어 있으면 기본 카테고리를 만든다. 만들었으면 True."""
        if self.all():
            return False
        self.save(DEFAULT_CATEGORIES)
        return True


class BudgetStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "budgets.jsonl"

    def all(self) -> dict[str, int]:
        budgets: dict[str, int] = {}
        for line_no, raw in read_jsonl(self.path):
            month, amount = raw.get("month"), raw.get("amount")
            if not isinstance(month, str) or type(amount) is not int or amount < 1:
                raise corrupted(self.path, line_no)
            budgets[month] = amount
        return budgets

    def set(self, month: str, amount: int) -> None:
        budgets = {**self.all(), month: amount}
        write_jsonl(self.path, ({"month": m, "amount": a} for m, a in sorted(budgets.items())))


class RecurringStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "recurring.jsonl"

    def all(self) -> list[RecurringRule]:
        return list(_stream_models(self.path, RecurringRule))

    def save(self, rules: Iterable[RecurringRule]) -> None:
        write_jsonl(self.path, (rule.to_dict() for rule in rules))


class SequenceStore:
    """마지막으로 발급한 번호. 거래를 지워도 그 id를 다시 쓰지 않게 해 준다."""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "sequences.jsonl"

    def _all(self) -> dict[str, int]:
        result: dict[str, int] = {}
        for line_no, raw in read_jsonl(self.path):
            name, last = raw.get("name"), raw.get("last")
            if not isinstance(name, str) or type(last) is not int:
                raise corrupted(self.path, line_no)
            result[name] = last
        return result

    def last(self, name: str, items: Iterable[Any]) -> int:
        """기록된 번호와 실제 데이터 중 큰 쪽. 기록 파일이 없어져도 id가 겹치지 않는다."""
        return max(self._all().get(name, 0), max((item.number for item in items), default=0))

    def record(self, name: str, last: int) -> None:
        values = {**self._all(), name: last}
        write_jsonl(self.path, ({"name": n, "last": v} for n, v in values.items()))
