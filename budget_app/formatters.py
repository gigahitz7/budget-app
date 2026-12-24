"""출력 모양만 담당한다. 외부 라이브러리 없이 한글 폭까지 맞춰 표를 만든다."""
from __future__ import annotations

import unicodedata
from collections.abc import Sequence

from .models import MonthlySummary, RecurringRule, Transaction


def display_width(text: str) -> int:
    """터미널에서 차지하는 칸 수. 한글은 2칸, 결합 문자는 0칸이라 len()으로는 어긋난다."""
    return sum(
        0 if unicodedata.combining(ch) else 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        for ch in text
    )


def table(headers: Sequence[str], rows: Sequence[Sequence[str]], right: frozenset[int]) -> str:
    """right에 든 열 번호(금액 등)는 오른쪽 정렬한다."""
    lines = [headers, *rows]
    widths = [max(display_width(line[i]) for line in lines) for i in range(len(headers))]

    def render(line: Sequence[str]) -> str:
        cells = []
        for i, cell in enumerate(line):
            space = " " * (widths[i] - display_width(cell))
            cells.append(space + cell if i in right else cell + space)
        return " | ".join(cells).rstrip()

    rule = "-+-".join("-" * width for width in widths)
    return "\n".join([render(headers), rule, *(render(row) for row in rows)])


def transactions_table(items: Sequence[Transaction]) -> str:
    rows = [
        (tx.id, tx.date, tx.type, tx.category, f"{tx.amount:,}", tx.memo, ", ".join(tx.tags))
        for tx in items
    ]
    return table(
        ("ID", "날짜", "타입", "카테고리", "금액", "메모", "태그"), rows, right=frozenset({4})
    )


def recurring_table(rules: Sequence[RecurringRule]) -> str:
    rows = [
        (r.id, f"매달 {r.day}일", r.type, r.category, f"{r.amount:,}", r.memo, ", ".join(r.tags))
        for r in rules
    ]
    return table(
        ("ID", "날짜", "타입", "카테고리", "금액", "메모", "태그"), rows, right=frozenset({4})
    )


def summary_text(summary: MonthlySummary, top: int) -> str:
    lines = [f"[{summary.month} 요약]"]
    if summary.count == 0:
        lines.append("데이터 없음")
    else:
        lines += [
            f"총 수입: {summary.income:,}원",
            f"총 지출: {summary.expense:,}원",
            f"잔액: {summary.balance:,}원",
        ]
    if summary.budget is not None:
        lines.append(f"예산: {summary.budget:,}원 (사용률 {summary.usage_percent:.1f}%)")
        if summary.over_budget:
            lines.append(f"[경고] 예산을 {summary.over_budget:,}원 초과했습니다!")
    if summary.top_expenses:
        lines += ["", f"지출 TOP {top}"]
        lines += [
            f"{rank}) {name} {amount:,}원"
            for rank, (name, amount) in enumerate(summary.top_expenses, start=1)
        ]
    return "\n".join(lines)
