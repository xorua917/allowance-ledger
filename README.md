# ALLOWANCE LEDGER

**나만의 용돈 기입장**

수입·지출을 기록하고, 월 예산에서 얼마를 사용했는지 확인하는 터미널 가계부입니다. 거래는 UTF-8 JSONL에 저장하고 CSV로 가져오거나 내보낼 수 있습니다.

**Python 3.10+** · **Standard Library** · **JSONL** · **CSV**

[빠른 시작](#빠른-시작) · [주요 기능](#주요-기능) · [보너스 미션](#보너스-미션-수행-결과) · [설계와 데이터 안전성](#설계와-데이터-안전성) · [10만 건 성능](#10만-건-성능) · [상세 문서](#상세-문서)

## 터미널 미리보기

가상 거래 세 건과 월 예산 50,000원을 등록한 뒤 실행한 월별 요약입니다. 수입·지출·잔액과 예산 초과 금액을 한 화면에서 확인할 수 있습니다.

```text
2026.01  /  MONTHLY LEDGER
────────────────────────────────────────────
수입                              +300,000원
지출                               -60,000원
잔액                               240,000원

월 예산                             50,000원
사용 금액                           60,000원
사용률                                120.0%

[경고] 월 예산 10,000원 초과

지출 상위 카테고리
01  food                            45,000원
02  transport                       15,000원
────────────────────────────────────────────
```

## 빠른 시작

Python 3.10 이상이 설치된 환경에서 이 README가 있는 폴더를 열고 실행합니다.

```sh
python -m budget_app add
python -m budget_app list -limit 5 -view compact
```

거래를 추가할 때 날짜(예: `2026-01-15`), 타입(`income` 또는 `expense`), 카테고리, 금액을 입력합니다. 기본 카테고리는 `food`, `transport`, `rent`, `salary`, `other`입니다. 메모와 태그는 빈 줄로 넘길 수 있습니다.

```sh
python -m budget_app budget set -month 2026-01 -amount 50000
python -m budget_app summary -month 2026-01 -view compact
```

`list`, `search`, `summary`에 `-view compact`를 붙이면 좁은 화면에서도 읽기 쉬운 형식으로 표시합니다. 옵션을 생략하면 기존 표와 요약 형식으로 출력합니다. 모든 하위 명령에서 `-help`로 옵션을 확인할 수 있습니다.

## 주요 기능

예시는 `python -m budget_app` 뒤에 이어서 실행합니다. `TX-ID`는 조회 화면에서 복사한 전체 거래 ID로 바꿉니다.

| 목적 | 명령 예시 |
| --- | --- |
| 기록 · 수입과 지출을 추가하고 정정 | `add` · `update -id TX-ID -amount 12000` · `delete -id TX-ID` |
| 탐색 · 날짜, 카테고리, 메모, 태그로 조회 | `list -limit 5` · `search -category food -tag meal -view compact` |
| 분석 · 월별 잔액과 예산 사용률 확인 | `summary -month 2026-01` · `budget list` |
| 정리 · 카테고리와 월별 반복 거래 관리 | `category list` · `recurring generate -month 2026-02` |
| 교환 · UTF-8 CSV 가져오기와 내보내기 | `import -from january.csv` · `export -month 2026-01 -out report.csv` |
| 보호 · 저장 파일과 ZIP 백업 관리 | `backup` · `list -data-dir ./household` |

## 보너스 미션 수행 결과

| 보너스 과제 | 구현 결과 | 검증 근거 |
| --- | --- | --- |
| 백업 기능 | `backup`으로 `data/backups/`에 UTC 타임스탬프를 담은 ZIP을 생성합니다. | [ZIP과 원본 일치](tests/test_budget_app.py#L299) |
| 반복 내역 | `recurring add`로 규칙을 등록하고 `recurring generate -month 2026-02`로 대상 월의 거래를 생성합니다. | [말일 보정과 중복 방지](tests/test_budget_app.py#L310) |
| 출력 표 정렬 | 표준 라이브러리로 `list`와 `search`의 기본 표에서 한글·영문 열을 맞춥니다. | [한글·영문 열 정렬](tests/test_budget_app.py#L319) |
| 저장 원자성 | `update`와 `delete`는 같은 폴더의 임시 파일에 쓴 뒤 `os.replace`로 교체합니다. | [교체 실패 시 원본 보존](tests/test_budget_app.py#L203) |

**보너스 과제 4개 구현 · 검증 테스트 4개 통과**

## 설계와 데이터 안전성

```mermaid
flowchart TB
    CLI["CLI<br/>명령 · 입력"]
    Service["BudgetService<br/>가계부 규칙"]
    Reporting["Reporting<br/>표 · 월별 요약"]
    CSV["CSV I/O<br/>검증 · 변환"]
    Store["LedgerStore<br/>잠금 · 파일 교체"]
    JSONL[("JSONL 저장")]
    Transaction["Transaction<br/>거래 데이터"]

    CLI --> Service
    CLI --> Reporting
    Service --> CSV
    Service --> Store
    CSV --> Store
    Store --> JSONL
    Store -.-> Transaction
```

`BudgetService`가 검색 조건과 예산·카테고리 규칙을 적용합니다. `LedgerStore`는 파일 잠금과 원자적 교체를 맡고, `Transaction`은 CLI와 저장소가 공유하는 거래 데이터의 타입과 변환 규칙을 정의합니다. 조회의 반환 타입 `Iterator[Transaction]`은 거래를 한 건씩 소비할 수 있음을 나타냅니다.

기본 저장 폴더는 `data/`입니다. 첫 실행에서 거래 `transactions.jsonl`, 카테고리 `categories.jsonl`, 예산 `budgets.jsonl`, 반복 규칙 `recurring.jsonl`을 초기화합니다. JSONL은 구조와 태그 배열을 유지하며 한 줄씩 읽을 수 있고, CSV는 스프레드시트와 데이터를 교환하는 데 사용합니다.

CSV 내보내기 헤더는 `date,type,category,amount,memo,tags`입니다. 가져올 때 처음 네 열은 필수이며 `memo`, `tags`는 선택입니다. 전체 행을 검증한 뒤 거래 파일을 교체하므로 잘못된 행이 있으면 기존 거래를 유지합니다. [저장 규격과 롤백 예시](docs/engineering.md#저장-규격)

## 10만 건 성능

![가상 거래 10만 건에서 측정한 조회·요약·검색·수정·CSV 가져오기 시간. 눈금은 로그 스케일입니다.](assets/charts/operation-times.svg)

Windows 11 · Python 3.12.14에서 각 동작을 3회 측정한 중앙값입니다. 최신 20건 조회는 **1.01 ms**, 전체 태그 검색은 **382.13 ms**였습니다. 10만 건을 모두 읽을 때 Python 할당 피크는 한 건씩 소비하면 **0.064 MiB**, 리스트에 유지하면 **48.04 MiB**였습니다. [측정 조건, 병목 및 SQLite 색인 시제품](docs/benchmarks.md)

## 테스트

```sh
python -m unittest discover -s tests -v
```

기본 출력과 Compact 출력, 입력 오류와 종료 코드, CSV 왕복, JSONL 저장 및 원자적 교체를 검증합니다. 명령이 실패하면 오류 원인과 해결 힌트를 표준 오류에 출력합니다.

## 상세 문서

- [명령 참조와 내부 설계](docs/engineering.md) · 출력 규칙, CSV 스키마, 클래스 경계, 타입힌트, 파일 잠금
- [성능 측정과 재현 절차](docs/benchmarks.md) · 측정 결과, 메모리 차트, 색인 구축 비용, SVG 생성법
