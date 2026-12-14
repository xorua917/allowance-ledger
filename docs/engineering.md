# 명령 참조와 내부 설계

[README로 돌아가기](../README.md) · [성능 측정](benchmarks.md)

## 명령 참조

`python -m budget_app` 뒤에 명령을 붙입니다. `-month`처럼 단일 하이픈으로 표기하며 `--month`도 지원합니다. 하위 명령에 `-help`를 붙여 해당 옵션을 확인할 수 있습니다.

| 명령 | 입력과 사용 예시 |
| --- | --- |
| `add` | 날짜, 타입, 카테고리, 원 단위 금액, 메모·태그를 순서대로 입력합니다. |
| `list` | 최신순으로 기본 20건을 표시합니다. `list -limit 5` |
| `search` | 날짜·카테고리·타입·메모·태그를 조합합니다. `search -from 2026-01-01 -to 2026-01-31 -q 점심 -tag meal` |
| `update` | 전체 ID와 바꿀 필드를 입력합니다. `update -id TX-ID -amount 12000 -memo 점심` |
| `delete` | 조회 화면에서 복사한 전체 ID를 지정합니다. `delete -id TX-ID` |
| `summary` | 월과 지출 순위 개수(기본 3)를 지정합니다. `summary -month 2026-01 -top 2` |
| `budget` | `budget set -month 2026-01 -amount 50000`으로 설정하고 `budget list`로 확인합니다. |
| `category` | `category add`, `category list`, `category remove`로 관리합니다. |
| `import` · `export` | `import -from january.csv` · `export -out january.csv -month 2026-01` |
| `recurring` | `recurring add`로 등록하고 `recurring list` 또는 `recurring generate -month 2026-02`를 실행합니다. |
| `backup` | `data/backups/`에 UTC 타임스탬프가 담긴 ZIP을 씁니다. 다른 폴더에 풀고 `list -data-dir`로 확인합니다. |

`update`에는 `-date`, `-type`, `-category`, `-amount`, `-memo`, `-tags` 중 바꿀 값만 지정합니다. 빈 값을 전달해 메모나 태그를 지울 수 있습니다. 검색의 시작일과 종료일은 모두 포함하며, 조건을 모두 만족하는 거래를 최신순으로 표시합니다. 같은 날짜에서는 나중에 추가한 거래가 먼저 나옵니다. 반복일이 대상 월의 말일을 넘으면 말일로 보정하고, 같은 규칙으로 이미 생성한 월의 거래는 건너뜁니다.

### 출력 모드

`list`, `search`, `summary`에서 `-view standard`와 `-view compact`를 선택할 수 있습니다. 기본값은 `standard`입니다.

Compact 거래 보기에서는 날짜, 수입·지출, 카테고리, 부호 있는 금액, 메모·태그, 전체 ID를 순서대로 보여줍니다. 항목의 메모와 태그는 화면 폭에 맞춰 이어서 표시하고, 거래 ID는 복사할 수 있게 한 줄에 유지합니다. 화면이 ID 자체보다 좁으면 터미널이 해당 줄을 접습니다.

월별 Compact 요약은 수입·지출·잔액, 월 예산·사용 금액·사용률, 경고, 상위 지출 카테고리 순서입니다. 예산과 지출이 같으면 `100.0%`로 표시하고, 지출이 예산을 넘을 때 초과 금액을 표시합니다. 비어 있는 월에도 합계와 예산 상태를 확인할 수 있습니다.

Compact 보기는 터미널 폭에 따라 줄을 나눕니다. 리디렉션에서 폭을 읽기 어려우면 80칸을 기준으로 삼습니다. 한글은 두 칸으로 계산하고, 결합 문자·이모지의 흔한 조합은 한 덩어리로 취급합니다. 실제 칸 수는 터미널의 글꼴과 Unicode 설정에 따라 달라질 수 있습니다. 색상 없이 구분할 수 있도록 수입·지출과 경고를 글자로 표시합니다.

## 저장 규격

첫 접근에서 필요한 파일을 만들고, 이후 같은 폴더에서 기존 내역을 읽습니다. 여러 가계부를 관리하려면 `python -m budget_app list -data-dir ./household`처럼 저장 폴더를 지정합니다.

| 파일 | 저장하는 값 | 초기 상태 |
| --- | --- | --- |
| `transactions.jsonl` | ID, 날짜, 타입, 금액, 카테고리, 메모, 태그 배열 | 빈 파일 |
| `categories.jsonl` | 카테고리 이름 | `food`, `transport`, `rent`, `salary`, `other` |
| `budgets.jsonl` | 월, 예산 금액 | 빈 파일 |
| `recurring.jsonl` | 월별 반복일, 거래 내용 | 빈 파일 |

기존 카테고리 파일이 비어 있으면 `category add`로 등록합니다. 카테고리 이름을 사용하는 거래나 반복 규칙이 하나라도 있으면 삭제를 거부합니다. 확인과 삭제가 같은 잠금 안에서 실행되어 참조가 유지됩니다.

### JSONL과 CSV

| 형식 | 장점 | 비용 |
| --- | --- | --- |
| JSONL | 거래를 한 줄씩 처리하고 태그 배열과 값의 구조를 보존합니다. 선택 필드를 추가하기 쉽습니다. | 각 행에서 키를 반복하므로 공간을 더 씁니다. |
| CSV | 헤더를 공유하며 스프레드시트와 교환하기 쉽습니다. 이 데이터셋에서 파일이 더 작았습니다. | 날짜·금액의 타입을 복원해야 하며, 쉼표와 줄바꿈을 따옴표로 감싸야 합니다. |

거래 파일은 날짜 내림차순을 유지하고 태그는 배열로 보존해야 하므로 JSONL로 저장합니다. CSV는 호환성이 높은 교환 형식으로 사용합니다.

### CSV 가져오기와 롤백

UTF-8과 헤더가 필요합니다. 내보내기는 아래 순서로 헤더를 기록합니다.

| 열 | 입력 |
| --- | --- |
| `date` | 거래일 `YYYY-MM-DD`, 필수 |
| `type` | `income` 또는 `expense`, 필수 |
| `category` | 먼저 등록한 이름, 필수 |
| `amount` | 원 단위 양수 정수, 필수 |
| `memo` | 자유 텍스트, 선택 |
| `tags` | 쉼표로 구분한 태그, 선택 |

```csv
date,type,category,amount,memo,tags
2026-01-01,income,salary,300000,용돈,monthly
2026-01-15,expense,food,45000,"점심, 장보기","meal,work"
2026-01-18,expense,transport,15000,교통비,travel
```

가져오기는 파일을 임시 공간에 복사하고, 각 행을 검증해 SQLite에 스테이징한 뒤, 정렬한 결과를 기존 JSONL과 병합합니다. 2행이 정상이어도 3행의 카테고리가 미등록이면 배치 전체가 반영되지 않습니다.

```text
[오류] CSV 3행: 미등록 카테고리입니다: unregistered
[힌트] category add로 먼저 등록하세요.
```

같은 바이트의 CSV를 다시 가져오면 이미 저장된 행을 `skipped`로 집계합니다. 내용이 바뀐 CSV는 새 가져오기로 처리합니다. 내보내기는 `-month YYYY-MM` 또는 `-from YYYY-MM-DD -to YYYY-MM-DD`로 범위를 지정합니다. 출력 파일이 있으면 보존하고 새 경로를 안내합니다.

## 클래스 경계와 타입

| 코드 | 책임과 분리 이유 |
| --- | --- |
| [`Transaction`](../budget_app/models.py) | ID, 날짜, 원 단위 정수 금액, 타입, 태그 배열을 한 거래 값으로 정의합니다. CLI, CSV와 저장소가 같은 구조로 변환할 수 있습니다. |
| [`BudgetService`](../budget_app/service.py) | 검색 조건, 사용 중인 카테고리 삭제 금지, 예산과 월별 집계 규칙을 적용합니다. 출력 형식과 파일 구현에 관계없이 업무 규칙을 테스트할 수 있습니다. |
| [`LedgerStore`](../budget_app/storage.py) | JSONL 초기화, 최신순 스트림, 잠금과 원자적 교체를 맡습니다. 서비스가 변경할 거래를 결정하면 저장소가 파일에 반영합니다. |
| [CLI](../budget_app/cli.py) · [Reporting](../budget_app/reporting.py) · [CSV I/O](../budget_app/csv_io.py) | CLI는 입력을 파싱하고 저장소와 서비스를 구성합니다. Reporting은 같은 거래·집계 값을 표준 또는 Compact 화면으로 포맷합니다. CSV I/O는 교환 파일을 검증하고 저장소의 세션과 거래 스트림을 사용합니다. |

날짜는 `date`, 금액은 `int`, 타입은 `Literal["income", "expense"]`입니다. 입력과 반환 형식을 명시하면 편집기와 정적 검사기가 호출 위치에서 잘못 연결한 값을 찾고, 호출자는 함수의 계약을 확인할 수 있습니다.

```python
from budget_app.models import Transaction, TransactionPatch
from budget_app.service import BudgetService


def change_amount(service: BudgetService, entry: Transaction, amount: int) -> None:
    changes: TransactionPatch = {"amount": amount}
    service.update(entry.id, changes)
```

위 함수에 `"12000"`을 금액으로 전달하면 타입 검사기가 `int`가 필요한 위치를 알려줍니다. 실제 CLI 입력 검증은 `positive_integer()`가 맡습니다. `TransactionPatch`에는 바꿀 키만 넣고, `Iterator[Transaction]` 반환 타입은 거래를 한 건씩 받을 수 있음을 나타냅니다.

### 스트리밍과 원자적 갱신

- `read_rows()`는 JSONL을 한 줄씩 디코딩·검증해 `yield`합니다. `LedgerStore.transactions()`는 시작일보다 오래된 첫 거래를 만나면 날짜 범위 조회를 끝냅니다.
- `BudgetService.entries()`는 필터를 한 건씩 적용합니다. `list -limit N`은 `islice`로 N건에서 멈추며 두 출력 모드 모두 받은 스트림을 순차 소비합니다.
- `csv_rows()`는 각 행을 검증해 SQLite 스테이징으로 넘깁니다. 정렬한 결과를 기존 거래와 병합한 후 JSONL을 교체합니다.

같은 저장 폴더의 프로세스는 `.ledger.lock`을 사용해 작업을 직렬화합니다. 잠금은 50 ms 간격으로 최대 5초 재시도합니다. 파일 갱신은 같은 폴더의 임시 파일을 준비해 `fsync`한 뒤 `os.replace`로 교체합니다. 검증이나 교체가 실패하면 원본이 유지됩니다.

## 오류와 종료 코드

`cli_errors` 데코레이터는 진입점을 감싸 입력·저장 오류의 원인과 해결 힌트를 표준 오류에 출력하고 종료 상태를 반환합니다.

| 종료 코드 | 상황 |
| --- | --- |
| `0` | 성공 또는 도움말 표시 |
| `2` | 입력, 파일 형식 또는 저장 처리 실패 |
| `130` | 사용자 중단 |

날짜 입력이 잘못되면 `날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).`와 `예: 2026-01-15` 안내를 표시합니다. 이미 있는 파일로 CSV를 내보낼 때는 기존 파일을 보존하고 새 이름을 안내합니다.
