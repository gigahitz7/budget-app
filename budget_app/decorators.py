"""공통 관심사(예외 처리, 실행 로그, 시간 측정)를 기능 코드에서 분리한다."""
from __future__ import annotations

import functools
import logging
import os
import sys
import time
from collections.abc import Callable
from typing import ParamSpec, TypeVar

from .errors import BudgetAppError

P = ParamSpec("P")
R = TypeVar("R")

logger = logging.getLogger("budget_app")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_INTERRUPTED = 130


def print_error(message: str, hint: str) -> None:
    print(f"[오류] {message}", file=sys.stderr)
    print(f"[힌트] {hint}", file=sys.stderr)


def handle_errors(func: Callable[P, int]) -> Callable[P, int]:
    """예외를 '원인 + 힌트' 메시지와 종료 코드로 바꾼다. 스택트레이스는 로그에만 남긴다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return func(*args, **kwargs)
        except BudgetAppError as error:
            logger.warning("%s: %s", type(error).__name__, error.message)
            print_error(error.message, error.hint)
        except (EOFError, KeyboardInterrupt):
            print(file=sys.stderr)
            print_error("입력이 중단되어 저장하지 않았습니다.", "명령을 다시 실행해 끝까지 입력하세요.")
            return EXIT_INTERRUPTED
        except BrokenPipeError:
            # `list | head`처럼 받는 쪽이 먼저 끝난 경우. 종료 때 또 쓰지 않게 출력을 버린다.
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except OSError as error:
            logger.exception("파일 오류")
            print_error(
                f"파일을 처리할 수 없습니다: {error.filename or ''} ({error.strerror})",
                "경로가 맞는지, 읽기/쓰기 권한이 있는지 확인하세요.",
            )
        except Exception as error:  # 예상 못 한 버그도 스택트레이스를 화면에 보이지 않는다
            logger.exception("예상하지 못한 오류")
            print_error(
                f"예상하지 못한 문제가 발생했습니다 ({type(error).__name__}).",
                "데이터 폴더의 app.log에서 자세한 내용을 확인하세요.",
            )
        return EXIT_ERROR

    return wrapper


def log_execution(func: Callable[P, R]) -> Callable[P, R]:
    """시작과 성공을 기록한다. 금액이나 메모 같은 개인 정보는 남기지 않는다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        logger.info("시작 %s", func.__name__)
        result = func(*args, **kwargs)
        logger.info("완료 %s", func.__name__)
        return result

    return wrapper


def measure_time(func: Callable[P, R]) -> Callable[P, R]:
    """걸린 시간을 기록한다. finally라서 중간에 실패해도 남는다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        started = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            logger.info("시간 %s %.1fms", func.__name__, (time.perf_counter() - started) * 1000)

    return wrapper
