"""입력 검증: 문자열을 받아 올바른 값으로 바꾸거나 ValidationError를 낸다.

대화형 입력, 옵션, CSV가 모두 이 함수들을 거치므로 규칙이 한 곳에만 있다.
"""
from __future__ import annotations

import re
from datetime import date
from typing import cast

from .errors import ValidationError
from .models import TxType

MAX_AMOUNT = 999_999_999_999
MAX_CATEGORY_LENGTH = 20


def parse_date(text: str) -> str:
    value = text.strip()
    error = ValidationError("날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2024-01-15")
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise error
    try:
        date.fromisoformat(value)  # 2024-13-40처럼 모양만 맞는 날짜를 거른다
    except ValueError:
        raise error from None
    return value


def parse_month(text: str) -> str:
    value = text.strip()
    if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", value) or value.startswith("0000"):
        raise ValidationError("월 형식이 올바르지 않습니다 (YYYY-MM).", "예: 2024-01")
    return value


def parse_type(text: str) -> TxType:
    value = text.strip().lower()
    if value not in ("income", "expense"):
        raise ValidationError(
            f"허용되지 않은 타입입니다: {value or '(빈 값)'}",
            "income(수입) 또는 expense(지출) 중 하나를 입력하세요.",
        )
    return cast(TxType, value)


def parse_amount(text: str) -> int:
    value = text.strip()
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(,[0-9]{3})+", value):
        raise ValidationError("금액은 양수 정수여야 합니다.", "예: 15000 또는 15,000")
    digits = value.replace(",", "").lstrip("0")
    if not digits:
        raise ValidationError("금액은 0보다 커야 합니다.", "예: 15000")
    if len(digits) > len(str(MAX_AMOUNT)):
        raise ValidationError("금액이 너무 큽니다.", f"최대 {MAX_AMOUNT:,}원까지 입력할 수 있습니다.")
    return int(digits)


def parse_positive_int(text: str, name: str) -> int:
    value = text.strip()
    if not re.fullmatch(r"[0-9]{1,9}", value) or int(value) < 1:
        raise ValidationError(f"{name} 값은 1 이상의 정수여야 합니다.", f"예: {name} 5")
    return int(value)


def parse_day(text: str) -> int:
    day = parse_positive_int(text, "--day")
    if day > 31:
        raise ValidationError("반복 날짜는 1~31 사이여야 합니다.", "예: --day 25")
    return day


def parse_category_name(text: str) -> str:
    value = " ".join(text.split()).lower()
    if not value:
        raise ValidationError("카테고리 이름이 비어 있습니다.", "예: food")
    if len(value) > MAX_CATEGORY_LENGTH:
        raise ValidationError(
            "카테고리 이름이 너무 깁니다.", f"{MAX_CATEGORY_LENGTH}자 이하로 입력하세요."
        )
    return value


def parse_memo(text: str) -> str:
    return " ".join(text.split())


def parse_tags(text: str) -> tuple[str, ...]:
    """'점심, 회사, 점심' -> ('점심', '회사'). 순서는 지키고 중복은 뺀다."""
    names = (" ".join(part.split()) for part in text.split(","))
    return tuple(dict.fromkeys(name for name in names if name))
