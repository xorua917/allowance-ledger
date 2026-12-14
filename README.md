# 나만의 용돈 기입장

수입과 지출을 기록하고, 월별 예산을 얼마나 사용했는지 확인하는 콘솔 가계부입니다.

**Python 3.10+** · 표준 라이브러리 · UTF-8 JSONL · CSV 가져오기·내보내기

[빠른 시작](#빠른-시작) · [명령 예시](#명령-예시) · [저장 규격](#저장-규격) · [설계와 타입](#설계와-타입) · [10만 건 벤치마크](#10만-건-벤치마크)

```text
2026-01 월별 요약
총 수입: 300,000원
총 지출: 60,000원
잔액: 240,000원
예산: 50,000원 (사용률 120.0%)
[경고] 월 예산을 10,000원 초과했습니다.
지출 TOP
1) food 45,000원
2) transport 15,000원
```

## 빠른 시작

이 README가 있는 폴더에서 실행합니다. `add`에 날짜, 타입, 카테고리, 금액을 입력합니다. 메모와 태그는 빈 줄로 넘길 수 있습니다.

```sh
python -m budget_app -help
python -m budget_app add
python -m budget_app list -limit 5
python -m budget_app budget set -month 2026-01 -amount 50000
python -m budget_app summary -month 2026-01 -top 2
```

저장 메시지의 거래 ID는 수정과 삭제에 사용합니다. 같은 저장 폴더에서 다시 실행하면 이전 내역을 조회할 수 있습니다. 예산과 지출이 같을 때는 사용률을 `100.0%`로 표시하고, 지출이 예산을 넘으면 위 예시처럼 초과 금액을 표시합니다.

## 명령 예시

아래 예시는 `python -m budget_app` 뒤에 붙여 실행합니다. `-month`처럼 단일 하이픈을 기본으로 표기하고, 안내문 예제의 `--month`도 지원합니다. 모든 하위 명령에서 `-help`를 사용할 수 있습니다.

| 명령 | 입력 | 사용 예시 |
| --- | --- | --- |
| `add` | 날짜, 타입, 카테고리, 금액, 메모·태그 | `add` 후 질문에 답합니다. |
| `list` | 최신순 조회 건수, 기본 20건 | `list -limit 5` |
| `search` | 기간, 카테고리, 타입, 메모, 태그 | `search -category food -q 점심 -tag meal` |
| `update` | 거래 ID와 변경할 필드 | `update -id TX-거래ID -amount 12000 -memo 점심` |
| `delete` | 거래 ID | `delete -id TX-거래ID` |
| `summary` | 월, 지출 카테고리 순위 개수 | `summary -month 2026-01 -top 3` |
| `budget` | 설정할 월과 금액, 조회할 월 | `budget set -month 2026-01 -amount 50000`, `budget list` |
| `category` | 등록하거나 삭제할 이름 | `category add`, `category list`, `category remove` |
| `import` | 가져올 CSV 경로 | `import -from january.csv` |
| `export` | 출력 경로, 월 또는 시작일과 종료일 | `export -out january.csv -month 2026-01` |
| `backup` | 기본 저장 폴더의 스냅샷 | `backup` |
| `recurring` | 반복일과 거래 내용, 생성할 월 | `recurring add`, `recurring list`, `recurring generate -month 2026-02` |

- `update`는 옵션 방식입니다. `list`나 `search`에서 복사한 전체 ID와 `-date`, `-type`, `-category`, `-amount`, `-memo`, `-tags` 중 바꿀 값을 지정합니다. 빈 문자열을 전달하면 메모나 태그를 지울 수 있습니다.
- `search -from 2026-01-01 -to 2026-01-31`의 시작일과 종료일은 모두 포함됩니다. 조건을 함께 입력하면 전부 만족하는 거래를 최신순으로 보여줍니다. 같은 날짜에서는 나중에 추가된 거래가 먼저 표시됩니다.
- `backup`은 `data/backups/`에 UTC 타임스탬프가 담긴 ZIP을 생성합니다. 새 폴더에 압축을 푼 뒤 `list -data-dir`에 그 경로를 지정해 내역을 확인할 수 있습니다.
- 반복일이 대상 월의 말일을 넘으면 말일로 보정합니다. 같은 규칙과 월로 만들어진 거래는 다시 생성할 때 건너뜁니다.

## 저장 규격

저장소를 처음 사용하는 명령은 현재 폴더에 `data/`와 없는 파일을 만듭니다. 이후 같은 폴더를 열면 기존 파일을 읽습니다. 별도의 가계부를 만들려면 `python -m budget_app list -data-dir ./household`처럼 경로를 지정합니다.

| 파일 | 저장하는 값 | 파일이 없을 때 |
| --- | --- | --- |
| `transactions.jsonl` | 거래 ID, 날짜, 타입, 금액, 카테고리, 메모, 태그 배열 | 빈 파일을 만들고 거래마다 한 줄을 기록 |
| `categories.jsonl` | 카테고리 이름 | `food`, `transport`, `rent`, `salary`, `other`를 등록 |
| `budgets.jsonl` | 월과 예산 금액 | 빈 파일을 만들고 `budget set`부터 기록 |
| `recurring.jsonl` | 월별 반복일과 거래 내용 | 빈 파일을 만들고 `recurring add`부터 기록 |

기존 카테고리 파일이 비어 있으면 `category add`로 먼저 등록합니다. 카테고리 삭제는 그 이름을 쓰는 거래나 반복 규칙이 하나라도 있으면 거부합니다. 사용 여부 확인과 삭제가 같은 잠금 안에서 진행되어 참조가 유지됩니다.

### JSONL과 CSV

| 형식 | 장점 | 비용 | 사용하는 곳 |
| --- | --- | --- | --- |
| JSONL | 한 물리적 줄이 한 거래라 제너레이터로 읽기 쉽습니다. 태그를 배열로 보존하고 선택 필드를 확장할 수 있습니다. | 키 이름이 각 행마다 반복되어 파일이 커집니다. | 애플리케이션의 영구 저장 |
| CSV | 헤더를 공유해 이 예제에서는 파일이 더 작고, 스프레드시트나 다른 도구와 교환하기 쉽습니다. | 값이 텍스트로 전달되어 날짜와 금액을 해석해야 합니다. 쉼표·줄바꿈은 인용부호로 처리하고 태그 배열은 다시 분리해야 합니다. | 가져오기와 내보내기 |

거래를 날짜 내림차순으로 저장하고 태그 배열을 보존해야 하므로 JSONL을 원본으로 선택했습니다. CSV는 호환성을 위해 교환 형식으로 사용합니다.

### CSV 스키마

UTF-8과 헤더가 필요합니다. 내보내기는 아래 순서로 헤더를 기록합니다.

| 열 | 필수 | 의미와 예시 |
| --- | --- | --- |
| `date` | 예 | 거래일 · `2026-01-15` |
| `type` | 예 | 수입 `income` 또는 지출 `expense` |
| `category` | 예 | 먼저 등록한 이름 · `food` |
| `amount` | 예 | 원 단위 양수 정수 · `45000` |
| `memo` | 선택 | 자유 텍스트 · `"점심, 장보기"` |
| `tags` | 선택 | 쉼표로 나눈 태그 · `"meal,work"` |

```csv
date,type,category,amount,memo,tags
2026-01-01,income,salary,300000,용돈,monthly
2026-01-15,expense,food,45000,"점심, 장보기","meal,work"
2026-01-18,expense,transport,15000,교통비,travel
```

- **가져오기** · 모든 행을 임시 공간에서 검증하고 정렬한 뒤 한 번에 적용합니다. 예를 들어 2행이 정상이고 3행의 카테고리가 미등록이면 3행에서 중단하고 2행도 저장하지 않습니다. 같은 바이트의 CSV를 재시도하면 이미 남아 있는 행을 `skipped`로 집계합니다. 파일을 수정하면 별도 가져오기로 처리합니다.
- **내보내기** · `-month 2026-01` 또는 `-from 2026-01-01 -to 2026-01-31`을 지정합니다. 출력 위치에 파일이 있으면 기존 파일을 보존하고 다른 이름을 안내합니다.

## 설계와 타입

```mermaid
flowchart TB
    CLI["CLI · cli.py"]
    Service["BudgetService · 가계부 규칙"]
    Store["LedgerStore · 파일과 잠금"]
    Data[("JSONL 파일")]
    Model["Transaction · 거래 값"]
    CSV["csv_io.py · CSV 검증과 변환"]
    Report["reporting.py · 표와 요약 출력"]

    CLI --> Service
    CLI --> Report
    Service --> Store
    Service --> CSV
    CSV --> Store
    Store --> Data
    Service -.-> Model
    Store -.-> Model
```

| 경계 | 책임과 분리한 이유 |
| --- | --- |
| [`Transaction`](budget_app/models.py) | 날짜, 정수 금액, 타입, 태그처럼 한 거래의 데이터 구조를 정의합니다. CLI와 저장소가 같은 거래 형식을 사용합니다. |
| [`BudgetService`](budget_app/service.py) | 카테고리 등록 확인, 사용 중 삭제 거부, 검색 조건, 월별 합계와 예산 규칙을 적용합니다. 업무 규칙을 터미널 출력이나 저장 구현과 독립적으로 테스트할 수 있습니다. |
| [`LedgerStore`](budget_app/storage.py) | JSONL의 초기화·인코딩, 거래 날짜 정렬 유지, 잠금, 임시 파일과 원자적 교체를 맡습니다. 서비스는 거래를 변경해야 할지 결정하고 저장소는 그 변경을 안전하게 파일에 반영합니다. |
| [CLI](budget_app/cli.py)와 [출력 포맷터](budget_app/reporting.py) | 명령과 입력을 검증하고 사람이 읽는 표와 메시지로 출력합니다. 서비스의 `Summary` 데이터가 터미널 출력 형식과 독립적으로 유지됩니다. |

`Transaction`의 날짜는 `date`, 금액은 `int`, 타입은 `Literal["income", "expense"]`로 선언합니다. 입력과 반환 형태가 명확해 편집기와 정적 검사기가 잘못 연결한 값을 찾을 수 있습니다. 예를 들어 아래 함수에 문자열 `"12000"`을 금액으로 전달하면 타입 검사기가 `int`가 필요한 위치를 알려줍니다. 실제 CLI 입력의 범위 검증은 `positive_integer`가 수행합니다.

```python
from budget_app.models import Transaction, TransactionPatch
from budget_app.service import BudgetService


def change_amount(service: BudgetService, entry: Transaction, amount: int) -> None:
    changes: TransactionPatch = {"amount": amount}
    service.update(entry.id, changes)
```

`TransactionPatch`에는 바꿀 키만 넣습니다. `BudgetService.entries()`가 `Iterator[Transaction]`을 반환한다는 계약은 호출자가 거래를 한 건씩 소비할 수 있게 합니다.

### 스트리밍과 갱신

| 함수 | 한 건씩 읽는 이유 |
| --- | --- |
| `read_rows()` | JSONL 한 줄을 디코딩·검증해 `yield`하므로 거래 전체를 메모리에 보관할 필요가 없습니다. |
| `LedgerStore.transactions()` | 최신순 파일에서 날짜 범위를 적용합니다. 시작일보다 오래된 첫 거래를 만나면 읽기를 종료합니다. |
| `BudgetService.entries()` | 필터를 순차 적용하고 `list -limit N`은 `islice`로 지정한 행 수에서 멈춥니다. |
| `csv_rows()` | CSV의 각 행을 검증하고 임시 SQLite 스테이징에 넘깁니다. 정렬된 결과를 기존 거래 스트림과 병합합니다. |

같은 저장 폴더의 작업은 `.ledger.lock`으로 직렬화합니다. 잠금이 사용 중이면 50ms 간격으로 최대 5초 재시도하고, 시간 안에 획득하지 못하면 현재 명령이 끝난 뒤 다시 실행하도록 안내합니다. 수정·삭제·가져오기는 같은 디렉터리의 임시 파일에 쓴 뒤 `fsync`하고 `os.replace`로 교체합니다. 검증 또는 교체가 실패하면 원본 파일이 유지됩니다.

## 10만 건 벤치마크

가상 거래 100,000건을 하루 100건씩 생성했습니다. Windows 11 · Python 3.12.14에서 각 동작을 3회 실행한 중앙값입니다. CLI 실행 비용과 화면 출력은 측정에서 제외했습니다.

| 동작 | 중앙값 | 읽기·쓰기 범위 |
| --- | ---: | --- |
| 최신 거래 20건 | 1.01 ms | 20건에서 스트림을 종료 |
| 최근 한 달 요약 | 13.44 ms | 3,100건을 집계 |
| 태그 전체 검색 | 382.13 ms | 100,000건을 검사해 10건 반환 |
| 가장 오래된 거래 수정 | 1,089.39 ms | 대상 탐색 후 거래 파일 전체를 새로 기록 |
| 빈 가계부에 CSV 가져오기 | 2,995.73 ms | 100,000행 검증, 스테이징과 정렬, JSONL 기록 |
| SQLite 태그 인덱스 시제품 | 0.130 ms | 전체 검색과 동일한 ID 10개를 같은 순서로 반환 |

**병목** · 전체 태그 검색은 일치하는 거래가 10건이어도 `Transaction.from_record()`와 JSON 디코딩을 각각 100,000회 실행했습니다. 가장 오래된 거래 수정은 대상을 찾은 뒤 행 전체를 다시 직렬화해 파일을 교체합니다. CSV 가져오기 프로파일에서는 SQLite `executemany`, 행 검증, JSON 인코딩이 자체 실행 시간이 큰 단계였습니다.

**스트리밍 효과** · 100,000건을 소비할 때 Python 할당 메모리의 피크는 한 건씩 읽으면 **0.064 MiB**, 리스트로 전부 보관하면 **48.04 MiB**였습니다. 이 수치는 `tracemalloc`의 Python 할당 기준입니다.

**색인 개선안** · 반복 태그 검색에는 `(tag, day DESC, position, id)`를 인덱싱할 수 있습니다. 실험에서 인덱스 구축은 **680.48 ms**, 인덱스가 든 DB 파일은 **12.90 MiB**였습니다. 표의 0.130 ms는 연결을 재사용해 100회 실행한 ID 조회의 건당 시간입니다. 실제 적용 시에는 JSONL 원본의 변경을 감지해 인덱스를 무효화하거나 다시 만들어야 합니다. 현재 앱은 JSONL 스트리밍 경로를 사용합니다.

```sh
python -m benchmarks.ledger -rows 100000 -repeat 3
```

[벤치마크 코드](benchmarks/ledger.py) · [원시 측정값과 프로파일](benchmarks/results-100k.json)

## 오류와 테스트

[오류 처리 데코레이터 `cli_errors`](budget_app/cli.py)는 CLI 진입점의 입력·파일 예외를 처리하고, 원인과 해결 힌트를 표준 오류에 출력합니다. 키보드 중단과 상황별 종료 코드도 한곳에서 처리합니다.

| 종료 코드 | 상황 |
| ---: | --- |
| `0` | 명령 성공 또는 사용법 출력 |
| `2` | 잘못된 날짜·금액·옵션, CSV 검증 실패, 저장 오류 또는 잠금 시간 초과 |
| `130` | `Ctrl+C`로 사용자가 중단 |

<details>
<summary>실제 오류 출력 예시</summary>

```text
[오류] 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).
[힌트] 예: 2026-01-15

[오류] 금액은(는) 양수 정수여야 합니다.
[힌트] 쉼표와 소수점 없이 숫자를 입력하세요.

[오류] CSV 3행: 미등록 카테고리입니다: unknown
[힌트] category add로 먼저 등록하세요.
```

이 CSV 예시의 2행은 정상입니다. 가져오기 실패 후 `transactions.jsonl`을 비교해 파일 바이트가 같음을 확인했습니다.

</details>

```sh
python -m unittest discover -s tests -v
```

[테스트 코드](tests/test_budget_app.py)에서 재실행 후 저장 유지, 동시 기록, CSV 왕복, 중복 가져오기, 잘못된 행의 일괄 취소, 원자적 교체 실패를 재현합니다.
