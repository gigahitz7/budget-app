"""CSV 스키마(date,type,category,amount,memo,tags) 읽기와 쓰기."""
from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from pathlib import Path

from .errors import DataFileError
from .models import Transaction
from .storage import atomic_writer

COLUMNS = ("date", "type", "category", "amount", "memo", "tags")
REQUIRED = ("date", "type", "category", "amount")


def read_rows(path: Path) -> Iterator[tuple[int, dict[str, str]]]:
    """(줄 번호, 행)을 한 건씩 내보낸다. utf-8-sig는 엑셀이 붙이는 BOM도 처리한다."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            missing = [name for name in REQUIRED if name not in (reader.fieldnames or ())]
            if missing:
                raise DataFileError(
                    f"CSV 헤더에 필수 열이 없습니다: {', '.join(missing)}",
                    f"첫 줄을 {','.join(COLUMNS)} 형식으로 작성하세요.",
                )
            for row in reader:
                yield reader.line_num, {name: row.get(name) or "" for name in COLUMNS}
    except UnicodeDecodeError:
        raise DataFileError(
            f"UTF-8 파일이 아닙니다: {path}", "엑셀에서 'CSV UTF-8' 형식으로 다시 저장하세요."
        ) from None
    except csv.Error as error:
        raise DataFileError(f"CSV를 읽을 수 없습니다: {error}", "파일 형식을 확인하세요.") from None


def write_rows(path: Path, transactions: Iterable[Transaction]) -> int:
    count = 0
    with atomic_writer(path) as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(COLUMNS)
        for tx in transactions:
            writer.writerow(
                (tx.date, tx.type, tx.category, tx.amount, tx.memo, ",".join(tx.tags))
            )
            count += 1
    return count
