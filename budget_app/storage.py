"""파일 도구: JSONL 스트리밍 읽기와 원자적 쓰기. 가계부 규칙은 모른다."""
from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Any

from .errors import DataFileError


def read_jsonl(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    """한 줄씩 읽어 (줄 번호, 내용)을 내보내는 제너레이터. 메모리에는 늘 한 줄만 있다.

    깨진 줄은 건너뛰지 않고 멈춘다. 건너뛴 채 수정/삭제로 파일을 다시 쓰면
    그 줄이 영원히 사라지기 때문이다.
    """
    if not path.exists():
        return
    with path.open("rb") as file:
        for line_no, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except ValueError:  # JSON 오류와 UTF-8 오류가 모두 ValueError의 자식이다
                record = None
            if not isinstance(record, dict):
                raise corrupted(path, line_no)
            yield line_no, record


def corrupted(path: Path, line_no: int) -> DataFileError:
    return DataFileError(
        f"저장 파일이 손상되었습니다: {path} {line_no}번째 줄",
        "그 줄을 고치거나 backups 폴더의 백업 파일로 되돌리세요.",
    )


def _encode(record: Mapping[str, Any]) -> str:
    return json.dumps(record, ensure_ascii=False) + "\n"


@contextmanager
def atomic_writer(path: Path) -> Iterator[IO[str]]:
    """임시 파일에 모두 쓴 뒤 os.replace로 한 번에 바꾼다.

    도중에 오류가 나면 임시 파일만 지우므로 원본은 '완전한 예전 것' 그대로다.
    같은 폴더에 만드는 이유: 다른 디스크로는 원자적 교체가 안 된다.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as file:
            yield file
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def write_jsonl(path: Path, records: Iterable[Mapping[str, Any]]) -> None:
    """records를 한 건씩 받아 쓴다. 제너레이터를 넘기면 쓰기도 스트리밍이 된다."""
    with atomic_writer(path) as file:
        for record in records:
            file.write(_encode(record))


def append_jsonl(path: Path, record: Mapping[str, Any]) -> None:
    """파일 끝에 한 줄만 덧붙인다. 전체를 다시 쓰지 않아 빠르다."""
    line = _encode(record).encode("utf-8")  # 변환 오류는 파일을 열기 전에 난다
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        if file.seek(0, os.SEEK_END) > 0:
            file.seek(-1, os.SEEK_END)
            if file.read(1) != b"\n":  # 손으로 고쳐 마지막 줄바꿈이 없으면 줄이 붙는다
                line = b"\n" + line
        file.write(line)
        file.flush()
        os.fsync(file.fileno())
