# ALLOWANCE LEDGER

**나만의 용돈 기입장**

수입·지출을 기록하고, 월 예산에서 얼마를 사용했는지 확인하는 터미널 가계부입니다. 거래는 UTF-8 JSONL에 저장하고 CSV로 가져오거나 내보낼 수 있습니다.

**Python 3.10+** · **Standard Library** · **JSONL** · **CSV**

[동료평가 가이드](docs/peer-review-guide.md) · [실행 검증 기록](docs/verification.md) · [설계 노트](docs/engineering.md)

<!-- codyssey:toc:start -->

[터미널 미리보기](#터미널-미리보기) · [빠른 시작](#빠른-시작) · [원클릭 시연](#원클릭-시연) · [주요 기능](#주요-기능) · [보너스 미션 수행 결과](#보너스-미션-수행-결과) · [설계와 데이터 안전성](#설계와-데이터-안전성) · [코드 품질](#코드-품질) · [10만 건 성능](#10만-건-성능) · [테스트 및 검증 결과](#테스트-및-검증-결과) · [상세 문서](#상세-문서)

<!-- codyssey:toc:end -->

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

## 원클릭 시연

```sh
python scripts/demo.py
```

**실제 명령 33회로 22단계를 확인합니다.** 연습 장부에 교재비를 적고 예산 초과를 확인한 뒤, 금액을 고치고 CSV를 교환합니다. 실패해야 하는 명령은 오류와 종료 코드까지 확인해야 통과합니다. 시연이 끝나면 임시 장부를 정리합니다. 기존 `data/`는 건드리지 않습니다.

발표할 때는 `python scripts/demo.py --step`으로 한 단계씩 진행하세요. [동료평가 가이드](docs/peer-review-guide.md)에서 각 질문에 맞는 단계와 코드를 찾을 수 있습니다.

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

아래 네 항목은 동작을 직접 검증했습니다. [확인 절차](docs/peer-review-guide.md#보너스-확인)에서 테스트와 시연 단계를 볼 수 있습니다.

<!-- codyssey:bonus:start -->

| 보너스 과제 | 구현과 실행 | 검증과 상태 |
| --- | --- | --- |
| `R-021` 백업 | [`backup`](budget_app/storage.py#L178)이 `data/backups/`에 UTC 시각을 붙인 ZIP 생성 | VERIFIED · [네 파일과 바이트 대조](tests/test_integrity.py#L189) |
| `R-022` 반복 거래 | `recurring add` → [`recurring generate -month 2026-02`](budget_app/service.py#L195) | VERIFIED · [말일과 중복 방지](tests/test_integrity.py#L99) |
| `R-023` 표 정렬 | [`list -view compact`](budget_app/reporting.py#L170)로 좁은 화면에서 전체 ID와 금액 표시 | VERIFIED · [한영 정렬](tests/test_budget_app.py#L320) · [이모지](tests/test_compact_view.py#L87) |
| `R-024` 저장 원자성 | [`update`와 `delete`](budget_app/storage.py#L31)는 같은 폴더에 임시본을 쓰고 동기화한 뒤 교체 | VERIFIED · [세 가지 실패와 원본 보존](tests/test_integrity.py#L117) |

<!-- codyssey:bonus:end -->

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

`BudgetService`가 검색 조건과 예산·카테고리 규칙을 적용합니다. `LedgerStore`는 파일 잠금과 원자적 교체를 맡고, `Transaction`은 CLI와 저장소가 공유하는 거래 데이터의 타입과 변환 규칙을 정의합니다. 조회의 반환 타입 `Generator[Transaction, None, None]`은 거래를 한 건씩 소비할 수 있음을 나타냅니다.

기본 저장 폴더는 `data/`입니다. 첫 실행에서 거래 `transactions.jsonl`, 카테고리 `categories.jsonl`, 예산 `budgets.jsonl`, 반복 규칙 `recurring.jsonl`을 초기화합니다. JSONL은 구조와 태그 배열을 유지하며 한 줄씩 읽을 수 있고, CSV는 스프레드시트와 데이터를 교환하는 데 사용합니다.

CSV 내보내기 헤더는 `date,type,category,amount,memo,tags`입니다. 가져올 때 `date`, `type`, `category`, `amount`가 필수이며 `memo`, `tags`는 선택입니다. 헤더에 선언한 열은 각 행에 모두 있어야 합니다. 검증에 실패하면 한 건도 반영하지 않습니다. 동일 파일을 다시 읽으면 장부에 남아 있는 행은 건너뜁니다. [저장 규격과 롤백 예시](docs/engineering.md#저장-규격)

## 코드 품질

| 통합 직후 → 현재 | 직접 확인한 변화 |
| --- | --- |
| 최대 순환 복잡도 18 → 10 | 문자 폭 처리, 필터와 CSV 검증을 역할별로 분리 |
| 타입 오류 11 → 0 | 닫을 수 있는 제너레이터와 CLI 오류 반환 타입을 명시 |
| 구문 커버리지 95.4% → 97.5% | 쓰기 실패, 잠금, 손상된 입력과 재실행 검사 보강 |

[도구 버전과 측정 범위](docs/verification.md#코드-품질) · [정수와 문자열 타입 실험](docs/verification.md#타입-실험)

## 10만 건 성능

![가상 거래 10만 건에서 측정한 조회·요약·검색·수정·CSV 가져오기 시간. 눈금은 로그 스케일입니다.](assets/charts/operation-times.svg)

Windows 11 · Python 3.12.14에서 3회 측정한 중앙값입니다. 최신 20건은 **0.83ms**, 가장 오래된 거래의 메모 수정은 **841.14ms**였습니다. 메모 수정은 한 번의 순회로 바뀌어 24.6% 빨라졌고, 대량 가져오기는 이번 측정에서 17.0% 더 걸렸습니다. 10만 건을 순서대로 소비할 때 Python 할당 피크는 **0.026 MiB**, 리스트로 보관하면 **43.46 MiB**였습니다.

[수정 전후 8개 동작과 SQLite 색인 시제품](docs/benchmarks.md)

## 테스트 및 검증 결과

```sh
python -m unittest discover -s tests -v
```

Python 3.10.11과 3.12.14에서 각각 **45개 테스트 통과**. 기본 표와 Compact, 입력 검증, CSV 왕복, 원본 보존과 동시 쓰기를 확인했습니다. 성공은 0, 처리한 입력·파일 오류는 2, 사용자 중단은 130으로 종료합니다. [검증 결과와 미확인 범위](docs/verification.md)

## 상세 문서

- [동료평가 16문항](docs/peer-review-guide.md) · 시연 순서, 코드 위치, 설계 이유, 테스트 연결
- [실행 검증 기록](docs/verification.md) · 커버리지, 파일 오류, 타입 실험과 보너스 확인
- [명령 참조와 내부 설계](docs/engineering.md) · 출력 규칙, CSV 스키마, 클래스 경계, 타입힌트, 파일 잠금
- [성능 측정과 재현 절차](docs/benchmarks.md) · 측정 결과, 메모리 차트, 색인 구축 비용, SVG 생성법
