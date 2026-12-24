"""사용자에게 보여 줄 오류. 모든 오류는 '원인(message) + 해결 힌트(hint)'를 가진다."""
from __future__ import annotations


class BudgetAppError(Exception):
    """앱에서 예상할 수 있는 모든 오류의 부모."""

    def __init__(self, message: str, hint: str) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class ValidationError(BudgetAppError):
    """입력값이 규칙에 맞지 않음."""


class NotFoundError(BudgetAppError):
    """요청한 id나 카테고리가 없음."""


class ConflictError(BudgetAppError):
    """값은 맞지만 현재 데이터 상태에서는 할 수 없는 작업."""


class DataFileError(BudgetAppError):
    """저장 파일이나 CSV의 내용이 깨져 있음."""
