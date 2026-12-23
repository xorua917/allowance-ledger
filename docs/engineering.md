# 명령 참조와 내부 설계

[README로 돌아가기](../README.md) · [동료평가 가이드](peer-review-guide.md) · [검증 기록](verification.md) · [성능 측정](benchmarks.md)

## 명령 한 건이 처리되는 경로

```mermaid
flowchart LR
    User["입력과 옵션"] --> CLI["cli.py<br/>main · cli_errors"]
    CLI --> Service["service.py<br/>BudgetService"]
    Service --> Store["storage.py<br/>LedgerStore"]
    Service --> CSV["csv_io.py<br/>검증과 변환"]
    CSV --> Store
    CSV --> Stage[("임시 SQLite")]
    Store --> Files[("JSONL 네 파일")]
    Service -->|거래 스트림 또는 Summary| CLI
    CLI --> Output["reporting.py<br/>표와 월 요약"]
    Output --> Terminal["표준 출력"]
    CLI -->|오류와 힌트| Error["표준 오류"]
    Models["models.py<br/>공유 값과 검증 규칙"] -.-> Service
    Models -.-> CSV
    Models -.-> Store
```

예를 들어 `category remove`에서 CLI는 이름을 읽고, 서비스는 거래와 반복 규칙에서 그 이름을 찾습니다. 참조가 없을 때만 저장소가 파일을 교체합니다. 삭제 허용 조건이 달라지면 서비스에서, 잠금 방식이 바뀌면 저장소에서 수정할 수 있습니다. 출력 모드를 바꿀 때는 조회를 반복하지 않고 같은 결과를 다른 포매터에 건넵니다.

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

가져오기는 UTF-8과 UTF-8 BOM을 받습니다. 내보내기는 BOM 없는 UTF-8로 아래 순서의 헤더를 씁니다. `newline=""`과 `csv.reader`, `csv.writer`가 따옴표 안의 줄바꿈, 쉼표와 두 겹 따옴표를 처리합니다.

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

**선택 열과 잘린 행을 구별합니다.** 가져올 때는 열 이름을 기준으로 읽습니다. 네 필수 열은 한 번씩 있어야 하고 열 이름 중복은 거부합니다. `memo`와 `tags`는 헤더에서 생략할 수 있습니다. 여섯 열을 선언했다면 값이 없어도 마지막 쉼표 두 개가 필요합니다. 추가 열은 열 수 검사에 포함하고 거래에는 담지 않습니다. 빈 줄은 건너뜁니다.

1. `snapshot_csv`가 파일을 복사하며 전체 바이트의 SHA-256을 계산합니다. 도중에 입력 경로를 다른 파일로 바꿔도 이후 검증과 ID 계산은 같은 복사본을 봅니다.
2. `csv_rows`가 열 수, 날짜, 종류, 카테고리, 금액을 검사합니다. 잘못된 UTF-8은 해당 물리 행을, 여러 줄에 걸친 레코드의 값 오류는 그 레코드가 끝난 물리 행을 표시합니다.
3. `stage_rows`가 행을 임시 SQLite에 저장하고 현재 장부에 남은 ID를 제외합니다. 전체 파일 지문과 빈 줄을 제외한 데이터 순번으로 ID를 만들므로 금액·일자가 같은 두 행도 구분합니다.
4. `import_csv`가 날짜와 순번의 역순으로 새 행을 읽고 기존 거래와 병합합니다. `LedgerStore.add_sorted`가 한 번에 교체하며, 추가할 행이 없으면 거래 파일을 다시 쓰지 않습니다.

**일괄 거부를 택한 이유**는 일부 지출만 반영하면 잔액과 예산 사용률이 달라지고 재시도 시 어느 행을 빼야 할지 알기 어렵기 때문입니다. 정상인 2행 뒤에 음수인 3행을 넣은 [시연 17단계](../scripts/demo.py)의 표준 오류입니다.

```text
[오류] CSV 가져오기 실패 · CSV 검증 및 중복 확인 · CSV 3행: 금액은(는) 양수 정수여야 합니다.
신규 반영 0건 · 기존 거래 변경 없음
[힌트] 쉼표와 소수점 없이 숫자를 입력하세요.
```

검증 또는 임시 쓰기가 실패하면 배치 전체를 버립니다. `os.replace`에서 운영체제가 오류를 보고하면 결과를 미확인으로 표시하고 조회를 권합니다. 교체가 완료된 뒤 정리 오류가 발생하면 이미 처리한 건수를 알립니다. [실패 주입과 바이트 대조](verification.md#파일과-오류)

같은 바이트의 CSV를 다시 읽으면 장부에 남은 ID만 `skipped`에 포함합니다. 지운 행은 다시 들어올 수 있습니다. BOM, 줄바꿈, 순서, 값이 바뀌면 지문이 달라집니다. 수정본이나 내보낸 파일을 원래 장부에 다시 넣기 전에 별도 폴더에서 확인하세요. 내보내기는 `-month YYYY-MM` 또는 `-from YYYY-MM-DD -to YYYY-MM-DD`로 범위를 정합니다. 기존 출력 파일은 덮어쓰지 않습니다.

## 클래스 경계와 타입

| 코드 | 책임과 분리 이유 |
| --- | --- |
| [`Transaction`](../budget_app/models.py) | ID, 날짜, 원 단위 정수 금액, 타입, 태그 배열을 한 거래 값으로 정의합니다. CLI, CSV와 저장소가 같은 구조로 변환할 수 있습니다. |
| [`RecurringRule`](../budget_app/models.py) | 반복일과 원래 거래 조건을 보관합니다. 매달 달라지는 실제 거래일은 `BudgetService.generate`에서 말일로 보정합니다. |
| [`Summary`](../budget_app/service.py) | 건수·수입·지출·상위 지출·예산을 묶어 전달합니다. 두 출력 모드가 같은 합계에서 시작하므로 결과를 비교하기 쉽습니다. |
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

위 함수에 `"12000"`을 금액으로 전달하면 타입 검사기가 `int`가 필요한 위치를 알려줍니다. 실제 CLI 입력 검증은 `positive_integer()`가 맡습니다. `TransactionPatch`에는 바꿀 키만 넣고, `Generator[Transaction, None, None]`은 한 건씩 읽는 기능과 조기 종료 시 호출할 `close()`를 함께 표현합니다. [정수와 문자열의 검사 결과](verification.md#타입-실험)

### 스트리밍과 원자적 갱신

**조회** · `read_rows`는 바이너리 파일을 한 줄씩 읽고 UTF-8을 해석합니다. 뒤에 잘못된 바이트가 있어도 요청한 첫 줄의 디코딩을 방해하지 않습니다. `LedgerStore.transactions`는 읽은 구간의 최신순을 확인하고 종료일보다 최신인 거래는 넘기며 시작일보다 오래된 첫 거래에서 멈춥니다. 조기 종료한 조회는 읽지 않은 뒷부분의 무결성까지 검사하지 않습니다.

`BudgetService.entries`는 조건을 모두 만족한 거래만 `islice`에 넘깁니다. `list -limit N`은 앞에서 N건만 읽고 `search`는 필요한 범위까지 읽습니다. 메모는 부분 일치, 태그는 한 항목 전체 일치이며 `casefold`로 대소문자를 맞춥니다. 두 출력 모드는 첫 거래로 빈 목록을 판별한 뒤 `chain`으로 다시 연결합니다. 전체 결과를 모으지 않아도 첫 줄을 표시할 수 있습니다. [10만 건 메모리 실측](benchmarks.md#스트리밍-메모리)

**수정과 삭제** · 같은 장부에서는 `.ledger.lock`으로 읽기와 쓰기를 직렬화합니다. 경쟁하면 50ms 간격으로 약 5초까지 기다립니다. 파일을 닫으면 잠금이 풀리고 잠금 파일은 남습니다.

| 경우 | 읽기와 검증 | 교체 전 처리 |
| --- | --- | --- |
| 일반 수정 | `update` → `rewrite` → `changed_rows`에서 한 번 순회 | 대상의 요청 필드만 바꾸고 카테고리와 변환 결과를 검증해 같은 위치에 씁니다. |
| 날짜 변경 | 첫 탐색에서 원래 거래를 확인한 뒤 다시 순회 | 날짜가 바뀌었을 때만 원래 위치에서 빼고 `heapq.merge`로 날짜순에 삽입합니다. |
| 삭제 | 대상 ID를 제외하고 끝까지 순회 | 일치하는 ID가 없거나 그 ID가 중복되면 임시본을 버립니다. |

`write_rows`는 같은 디렉터리의 임시 파일을 씁니다. 쓰기 스트림을 닫아 버퍼를 비운 뒤 `atomic_target`이 `fsync`를 호출하고 `os.replace`로 교체합니다. `closing`이 중간에 멈춘 입력 스트림을 닫고 `finally`가 남은 임시본을 정리합니다. 교체 전 실패하면 원본은 그대로입니다. 디렉터리의 디스크 동기화, 여러 파일의 동시 커밋, 잠금을 무시한 외부 편집이나 모든 파일시스템의 전원 장애 복구까지 보장하지 않습니다. 백업 ZIP은 별도 폴더에 풀어 확인하세요.

**반복 거래** · 규칙 ID와 대상 월에서 같은 거래 ID를 계산합니다. 2월 거래를 3월로 옮긴 뒤 2월 생성을 재실행해도 중복되지 않도록 기존 ID는 모든 달에서 찾습니다. 규칙의 거래를 삭제한 경우 같은 달에 다시 생성할 수 있습니다.

## 오류와 종료 코드

`cli_errors` 데코레이터는 진입점을 감싸 입력·저장 오류의 원인과 해결 힌트를 표준 오류에 출력하고 종료 상태를 반환합니다. `@wraps`가 함수 이름과 문서, `__wrapped__`를 유지하고 `ParamSpec`이 원래 인자 구성을 전달합니다. 각 하위 명령은 업무 규칙에 집중하고, 잘못된 옵션·파일 문제·입력 종료는 같은 경로로 안내합니다. 내부 구현 오류까지 일반 사용자 오류로 변환하면 결함 위치를 잃으므로 예상 밖의 `RuntimeError` 등은 호출자에게 전달합니다.

| 종료 코드 | 상황 |
| --- | --- |
| `0` | 성공 또는 도움말 표시 |
| `2` | 입력, 파일 형식 또는 저장 처리 실패 |
| `130` | 사용자 중단 |

날짜 입력이 잘못되면 `날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).`와 `예: 2026-01-15` 안내를 표시합니다. 이미 있는 파일로 CSV를 내보낼 때는 기존 파일을 보존하고 새 이름을 안내합니다.
