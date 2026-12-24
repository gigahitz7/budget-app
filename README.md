# 나만의 용돈 기입장

> 대전 코디세이 AI 올인원 1기 · AI/SW 도구학습 2-1 미션

터미널에서 쓰는 파일 기반 가계부입니다. 거래 추가·조회·검색·수정·삭제, 월별 요약, 예산 경고, 카테고리 관리, CSV 가져오기/내보내기를 지원합니다. **Python 3.10 이상**, 표준 라이브러리만 사용합니다.

## 실행 방법

설치할 것이 없습니다. 저장소 폴더에서 바로 실행합니다.

```bash
git clone https://github.com/gigahitz7/budget-app.git
cd budget-app
python -m budget_app --help          # 전체 명령
python -m budget_app search --help   # 명령별 사용법
python -m unittest                   # 자동 테스트
```

## 주요 명령

| 명령 | 하는 일 | 입력 방식 |
| --- | --- | --- |
| `add` | 거래 추가 | **대화형** |
| `list [--limit N]` | 최신순 목록 (기본 20건) | 옵션 |
| `search [--from] [--to] [--category] [--type] [--q] [--tag] [--limit]` | 조건을 **모두** 만족하는 거래, 최신순 (기본 50건) | 옵션 |
| `summary --month YYYY-MM [--top N]` | 수입·지출·잔액, 지출 상위 카테고리, 예산 사용률 | 옵션 |
| `update --id ID [--date] [--type] [--category] [--amount] [--memo] [--tags]` | 거래 수정 | **옵션 방식으로 고정** |
| `delete --id ID` | 거래 삭제 | 옵션 |
| `budget set --month YYYY-MM --amount N` / `budget show [--month]` | 예산 저장 / 조회 | 옵션 |
| `category add [이름]` / `list` / `remove 이름 [--replace-with 이름]` | 카테고리 관리 | 이름을 생략한 `add`는 대화형 |
| `import --from CSV` | CSV 일괄 등록 | 옵션 |
| `export --out CSV` + `--month` 또는 `--from`/`--to` | 기간을 골라 CSV 저장 (조건 1개 이상 필수) | 옵션 |
| `recurring add` / `list` / `remove` / `apply --month` | 반복 내역 (보너스) | 옵션 |
| `backup` | 전체 백업 (보너스) | - |

공통 옵션은 명령 앞뒤 어디에나 쓸 수 있습니다: `--data-dir DIR`(저장 폴더), `--verbose`(실행 로그와 시간 표시).

### 예시

```console
$ python -m budget_app add
날짜(YYYY-MM-DD): 2024-13-40
[오류] 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).
[힌트] 예: 2024-01-15
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): expense
카테고리(food, transport, rent, shopping, salary, etc): food
금액(양수): 15000
메모(선택): 점심
태그(쉼표로 구분, 없으면 엔터): meal
[저장 완료] id=TX-000001

$ python -m budget_app import --from examples/import.csv
[완료] imported=5, skipped=1
  - 7번째 줄: 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).

$ python -m budget_app list --limit 3
ID        | 날짜       | 타입    | 카테고리 |   금액 | 메모 | 태그
----------+------------+---------+----------+--------+------+-----------
TX-000006 | 2024-01-15 | expense | food     | 15,000 | 점심 | meal
TX-000001 | 2024-01-15 | expense | food     | 15,000 | 점심 | meal
TX-000005 | 2024-01-14 | expense | food     | 30,000 | 저녁 | 외식, 친구
(전체 6건 중 최신 3건, 더 보려면 --limit 6)

$ python -m budget_app budget set --month 2024-01 --amount 200000
[저장 완료] 2024-01 예산 200,000원

$ python -m budget_app summary --month 2024-01 --top 3
[2024-01 요약]
총 수입: 3,000,000원
총 지출: 230,000원
잔액: 2,770,000원
예산: 200,000원 (사용률 115.0%)
[경고] 예산을 30,000원 초과했습니다!

지출 TOP 3
1) rent 150,000원
2) food 60,000원
3) transport 20,000원

$ python -m budget_app category remove food
[오류] 사용 중인 카테고리라 삭제할 수 없습니다: food (거래 3건, 반복 내역 0건)
[힌트] 내역을 옮기며 삭제하려면: category remove food --replace-with <카테고리>
```

**계산 기준**: 잔액 = 총수입 - 총지출, 사용률 = 총지출 ÷ 예산 × 100. 100%를 **넘을 때만** 초과 경고를 냅니다.

## 저장 파일

저장 형식은 **JSONL**(한 줄에 JSON 하나, UTF-8)이고, 기본 위치는 실행한 폴더의 `./data`입니다. 폴더와 파일은 처음 실행할 때 자동으로 만들어집니다.

| 파일 | 한 줄의 모양 |
| --- | --- |
| `transactions.jsonl` | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "food", "memo": "점심", "tags": ["meal"], "recurring_key": ""}` |
| `categories.jsonl` | `{"name": "food"}` |
| `budgets.jsonl` | `{"month": "2024-01", "amount": 200000}` |
| `recurring.jsonl` | `{"id": "RC-0001", "day": 25, "type": "income", "amount": 3000000, "category": "salary", "memo": "월급", "tags": []}` |
| `sequences.jsonl` | `{"name": "TX", "last": 7}` : 마지막으로 발급한 번호 |
| `app.log` | 실행 기록. 메모와 금액은 남기지 않음 |
| `backups/` | `backup_날짜_시각.zip` |

카테고리 파일이 비어 있으면 기본 카테고리(food, transport, rent, shopping, salary, etc)를 자동으로 만들고 안내합니다. 카테고리 이름은 소문자로 통일합니다.

## CSV 스키마 (import / export 공통)

UTF-8, 헤더 포함. 예시는 [`examples/import.csv`](examples/import.csv)에 있습니다.

| 열 | 필수 | 설명 |
| --- | --- | --- |
| `date` | Y | `YYYY-MM-DD` |
| `type` | Y | `income` / `expense` |
| `category` | Y | 등록된 카테고리 |
| `amount` | Y | 양수 정수 |
| `memo` | N | 문자열 |
| `tags` | N | 쉼표로 구분한 문자열. 여러 개면 `"외식,친구"`처럼 따옴표로 감쌈 |

- **행 오류는 부분 성공**: 날짜나 금액이 잘못된 행만 건너뛰고, 줄 번호와 이유를 최대 10건까지 알려 줍니다. 한 줄의 오타 때문에 나머지를 다시 가져올 필요가 없습니다.
- **파일 오류는 전체 취소**: 필수 열이 없거나 UTF-8이 아니거나 저장에 실패하면 한 건도 등록하지 않습니다.
- id는 새로 발급합니다. 같은 파일을 두 번 가져오면 두 번 등록됩니다.
- export는 같은 이름의 파일이 있으면 덮어씁니다.

## 오류와 종료 코드

오류는 스택트레이스 대신 `[오류] 원인`과 `[힌트] 해결 방법`으로 표준 오류(stderr)에 출력합니다.

| 코드 | 뜻 |
| --- | --- |
| `0` | 정상 |
| `1` | 입력값, 데이터, 파일 오류 |
| `2` | 명령 형식 오류 (없는 명령, 필수 옵션 누락) |
| `130` | 입력 중단 (Ctrl+C, Ctrl+D). 저장하지 않음 |

```console
$ python -m budget_app delete --id TX-000099; echo "종료 코드 $?"
[오류] 없는 데이터입니다: id=TX-000099
[힌트] list 명령으로 id를 확인하세요.
종료 코드 1

$ python -m budget_app summary; echo "종료 코드 $?"
[오류] 명령 형식이 올바르지 않습니다: the following arguments are required: --month
[힌트] 사용법: python -m budget_app summary --help
종료 코드 2
```

---

## 설계 설명

### 1. 계층과 책임

```
사용자 → cli.py ──→ service.py ──→ repositories.py ──→ storage.py → data/*.jsonl
        입력·출력     가계부 규칙      무엇을 어디에        안전하게 읽고 쓰기
                        └──→ csv_io.py → *.csv
```

| 모듈 | 책임 | 모르는 것 |
| --- | --- | --- |
| `models.py` | 데이터의 모양 (`Transaction`, `RecurringRule`, `TransactionFilter`, `MonthlySummary`) | 파일, 화면 |
| `validators.py` | 문자열 검사와 변환. 대화형·옵션·CSV가 같은 규칙을 씀 | 파일, 화면 |
| `storage.py` | JSONL 스트리밍 읽기, 원자적 쓰기 | 가계부 규칙 |
| `repositories.py` | `TransactionRepository`, `CategoryStore`, `BudgetStore` 등 파일별 저장소 | 화면, 업무 규칙 |
| `service.py` | `BudgetService`: 요약, 예산, 카테고리 삭제 조건 같은 규칙 | `input()`, `print()` |
| `cli.py` / `formatters.py` | 명령 해석, 질문, 출력 / 표 모양 | 저장 형식 |
| `decorators.py` / `errors.py` | 공통 기능 / 오류 종류 | 개별 기능 |

화살표는 한 방향입니다. 위 계층은 아래 계층을 부르지만, 저장소는 서비스를, 서비스는 CLI를 import하지 않습니다.

**나눈 이유**: 바뀌는 이유가 서로 다르기 때문입니다. 저장 형식을 바꾸면 저장소만, 출력 문구를 바꾸면 CLI만 고치면 됩니다. 서비스는 `input()`을 부르지 않으므로 화면 없이도 테스트할 수 있습니다.

### 2. 제너레이터로 스트리밍하는 이유

`yield`는 값을 하나 내보내고 멈췄다가, 다음 값을 달라고 할 때 이어서 실행됩니다. 그래서 파일이 아무리 커도 메모리에는 지금 처리하는 한 줄만 있습니다.

```
read_jsonl()  →  stream()  →  find(조건)  →  heapq.nlargest(limit)  →  표 출력
 한 줄 읽기       거래로 변환     맞는 것만 통과     최신 limit건만 보관
```

**최신순과 스트리밍을 함께 지키는 방법**: 날짜는 입력 순서와 다를 수 있어서 끝까지 읽어야 최신 거래를 알 수 있습니다. 전체를 리스트로 만들어 정렬하는 대신, `heapq.nlargest`가 흘러오는 거래 중 상위 `limit`건만 들고 있게 했습니다.

거래 10만 건(16MB)에서 최신 20건을 조회할 때의 최대 메모리를 `tracemalloc`으로 잰 결과입니다.

| 방식 | 최대 메모리 |
| --- | --- |
| 전체를 리스트로 읽고 정렬 | 63.5MB |
| 제너레이터 + `heapq.nlargest` | **0.02MB** |

**남은 병목과 개선 방향**: 메모리는 해결했지만 조회할 때마다 파일을 끝까지 읽으므로 시간은 거래 수에 비례합니다.

- 월별 조회가 많다면: `transactions-2024-01.jsonl`처럼 월별로 파일을 나눠 필요한 달만 읽기
- id 조회가 많다면: id → 파일 위치(바이트)를 적은 색인 파일을 두고 바로 이동하기
- 거래가 수십만 건을 넘는다면: 색인과 트랜잭션을 갖춘 SQLite로 옮기기

용돈 기입장 규모에서는 색인을 거래와 맞춰 두는 비용이 더 커서 적용하지 않았습니다.

요약은 합계만 쌓고, export와 update/delete도 한 건씩 읽어 한 건씩 씁니다.

### 3. 데코레이터로 분리한 공통 기능

| 데코레이터 | 적용한 곳 | 하는 일 |
| --- | --- | --- |
| `@handle_errors` | `run()` 한 곳 | 모든 예외를 원인 + 힌트와 종료 코드로 변환 |
| `@log_execution` | 모든 `cmd_*` 함수 | 시작과 완료를 `app.log`에 기록 |
| `@measure_time` | 모든 `cmd_*` 함수 | 걸린 시간을 기록 |

**분리한 이유**: 데코레이터가 없으면 명령마다 같은 `try/except`, 로그, 시간 측정 코드가 반복됩니다. 분리하면 명령 함수에는 할 일만 남고, 오류 형식은 한 곳만 고치면 전체에 적용됩니다. `functools.wraps`로 원래 함수 이름을 유지해 로그에 `wrapper`가 아닌 `cmd_list`가 찍힙니다.

**주의한 점**: 제너레이터 함수에 `@measure_time`을 붙이면 제너레이터를 *만드는* 시간만 재고 끝납니다. 그래서 결과를 끝까지 소비하는 명령 함수에 붙였습니다.

### 4. 타입 힌트로 얻은 것

```python
def latest(self, condition: TransactionFilter, limit: int) -> tuple[list[Transaction], int]: ...
```

- 본문을 읽지 않아도 무엇을 넣고 무엇을 받는지 알 수 있습니다.
- `stream() -> Iterator[Transaction]`은 "리스트가 아니라 한 번만 흘러가는 값"이라는 약속입니다. `len()`을 쓰면 실행 전에 검사 도구가 잡아냅니다.
- `TxType = Literal["income", "expense"]`라서 `"incom"` 같은 오타도 검사에서 드러납니다.
- `parse_amount(text: str) -> int`처럼 검증 함수가 타입을 바꿔 주므로, 서비스에는 검사를 통과한 값만 들어옵니다.

개발할 때 `mypy --strict`로 검사해 오류 0건을 확인했습니다. (실행에는 필요 없습니다.)

### 5. 데이터를 안전하게 지키는 방법

| 상황 | 처리 |
| --- | --- |
| 수정·삭제 도중 프로그램이 꺼짐 | 같은 폴더의 임시 파일에 모두 쓴 뒤 `os.replace()`로 교체. 파일은 항상 **완전한 이전 상태 또는 완전한 새 상태** |
| 저장 파일의 한 줄이 깨짐 | 건너뛰지 않고 줄 번호를 알려 주며 멈춤. 건너뛴 채 다시 쓰면 그 줄이 영원히 사라지기 때문 |
| 거래를 지운 뒤 새로 추가 | 마지막 번호를 따로 저장해 지운 id를 다시 쓰지 않음 |
| 사용 중인 카테고리 삭제 | 막음. `--replace-with`를 주면 내역을 **먼저** 옮기고 이름을 나중에 지움 |
| 가져오기 도중 오류 | 전체를 한 번에 교체하므로 일부만 등록되는 일이 없음 |

`add`는 파일 끝에 한 줄만 덧붙입니다(append). 기존 내용을 건드리지 않아 전체를 다시 쓸 필요가 없습니다.

**JSONL을 고른 이유**

| | JSONL (저장용) | CSV (교환용) |
| --- | --- | --- |
| 장점 | 숫자와 목록(태그) 타입이 보존되고, 필드를 추가해도 예전 줄을 읽을 수 있음 | 엑셀에서 바로 열림 |
| 단점 | 필드 이름이 줄마다 반복되어 파일이 큼 | 모든 값이 문자열이고, 메모에 줄바꿈이 있으면 한 건이 여러 줄이 됨 |

**한계**: 한 사람이 한 번에 한 명령을 쓰는 것을 전제로 합니다. 두 터미널에서 동시에 저장하면 한쪽 변경이 사라질 수 있습니다. 새 번호를 확인하느라 `add`도 파일을 한 번 훑습니다.

## 보너스 과제

- [x] **백업**: `backup` → 타임스탬프가 붙은 zip. 복구는 압축을 풀어 `data/`에 덮어쓰기
- [x] **반복 내역**: `recurring apply --month`를 여러 번 실행해도 중복되지 않음. 31일 규칙은 2월에 말일로 조정
- [x] **표 정렬**: 한글이 터미널에서 2칸을 차지하는 것까지 계산 (`formatters.py`)
- [x] **저장 원자성**: 임시 파일 + `os.replace()` (`storage.atomic_writer`)

## 테스트

`python -m unittest`로 21개 테스트를 실행합니다. 기능별 정상 동작뿐 아니라 디스크 오류 때 원본 보존, 깨진 파일 처리, 프로그램을 새로 실행해도 데이터가 남는지, 2만 건 조회 시 메모리 1MB 미만도 확인합니다.
