# ALLOWANCE LEDGER

**나만의 용돈 기입장**

수입·지출을 기록하고, 월 예산에서 얼마를 사용했는지 확인하는 터미널 가계부입니다. 거래는 UTF-8 JSONL에 저장하고 CSV로 가져오거나 내보낼 수 있습니다.

**Python 3.10+** · **Standard Library** · **JSONL** · **CSV**

[PowerShell 시연 명령어](#동료평가-시연-가이드) · [동료평가 16문항](docs/peer-review-guide.md) · [실행 검증 기록](docs/verification.md) · [설계 노트](docs/engineering.md)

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

## 동료평가 시연 가이드

Windows의 VS Code에서 이 저장소를 열고 **같은 PowerShell 터미널**에서 1번부터 순서대로 실행하세요. 단계별로 **직접 입력과 자동 입력 중 하나만** 실행합니다. 자동 입력은 `@'`부터 마지막 줄까지 한 번에 복사하세요.

이 시연에서는 식비와 교통비로 예산을 초과한 뒤, 식비를 정정하고 교통비를 삭제합니다. [원클릭 시연](#원클릭-시연)과 별도로 진행하며 시연이 끝나도 CSV와 백업 파일이 남습니다.

<details>
<summary><strong>0. Python 설치</strong> · Python 3.10 이상이면 건너뛰세요</summary>

```powershell
python --version
```

Python이 없으면 [Windows용 Python 설치 관리자](https://docs.python.org/3/using/windows.html)를 설치합니다. 아래 명령은 패키지와 원본 사용 약관에 자동으로 동의하므로 약관을 확인한 뒤 실행하세요.

```powershell
winget install --id 9NQ7512CXL7T -e --accept-package-agreements --accept-source-agreements
```

VS Code를 다시 시작하고 기본 Python 버전을 설치합니다. 추가 라이브러리는 필요 없습니다.

```powershell
pymanager install default
python --version
```

</details>

### 1. 실행 환경 준비

`README.md`가 있는 폴더에서 실행합니다. `$demo`는 이번 시연 전용 폴더입니다. 처음부터 다시 시연하려면 이 블록을 다시 실행하세요.

```powershell
$env:PYTHONUTF8 = "1"
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
python -m budget_app -help
$demo = Join-Path $PWD ("demo-" + (Get-Date -Format "yyyyMMdd-HHmmss-fff"))
New-Item -ItemType Directory -Path $demo -ErrorAction Stop
```

<details>
<summary><strong>2~4. 수입과 지출 등록</strong> · 용돈 30만 원, 식비 4만 5천 원, 교통비 1만 5천 원</summary>

직접 입력할 때는 아래 표의 값을 왼쪽부터 한 줄씩 입력하세요. 자동 입력은 식비와 교통비 ID를 `$foodId`와 `$transportId`에 저장합니다. 직접 입력했다면 5번에서 확인한 전체 ID를 9번과 17번에서 입력하세요.

| 단계 | 날짜 | 타입 | 카테고리 | 금액 | 메모 | 태그 |
| --- | --- | --- | --- | ---: | --- | --- |
| 2 | 2026-01-01 | income | salary | 300000 | 용돈 | monthly |
| 3 | 2026-01-15 | expense | food | 45000 | 식비 | meal |
| 4 | 2026-01-18 | expense | transport | 15000 | 교통비 | travel |

### 2. 수입 등록

**직접 입력**

```powershell
python -m budget_app add -data-dir "$demo/data"
```

**자동 입력**

```powershell
@'
2026-01-01
income
salary
300000
용돈
monthly
'@ | python -m budget_app add -data-dir "$demo/data"
```

### 3. 식비 지출 등록

**직접 입력**

```powershell
python -m budget_app add -data-dir "$demo/data"
```

**자동 입력**

```powershell
@'
2026-01-15
expense
food
45000
식비
meal
'@ | python -m budget_app add -data-dir "$demo/data" | Tee-Object -Variable foodResult
$foodId = [regex]::Match(($foodResult -join "`n"), 'id=(TX-\S+)').Groups[1].Value
```

### 4. 교통비 지출 등록

**직접 입력**

```powershell
python -m budget_app add -data-dir "$demo/data"
```

**자동 입력**

```powershell
@'
2026-01-18
expense
transport
15000
교통비
travel
'@ | python -m budget_app add -data-dir "$demo/data" | Tee-Object -Variable transportResult
$transportId = [regex]::Match(($transportResult -join "`n"), 'id=(TX-\S+)').Groups[1].Value
```

</details>

<details>
<summary><strong>5~9. 조회, 검색, 예산과 수정</strong> · 사용률 120%에서 100%로</summary>

### 5. 거래 목록 조회

기본 목록은 최신 20건까지 표시합니다. 지금은 세 건이 보이고, 두 번째 명령에서는 교통비와 식비만 보입니다.

```powershell
python -m budget_app list -data-dir "$demo/data"
python -m budget_app list -limit 2 -data-dir "$demo/data"
```

### 6. 조건별 검색

```powershell
# 카테고리와 태그로 각각 식비 한 건 찾기
python -m budget_app search -category food -data-dir "$demo/data"
python -m budget_app search -tag meal -data-dir "$demo/data"

# 지출 두 건과 1월 거래 세 건 비교
python -m budget_app search -type expense -data-dir "$demo/data"
python -m budget_app search -from 2026-01-01 -to 2026-01-31 -data-dir "$demo/data"

# 한글 메모 검색
python -m budget_app search -q 식비 -data-dir "$demo/data"
```

### 7. 월 예산 설정 및 조회

```powershell
python -m budget_app budget set -month 2026-01 -amount 50000 -data-dir "$demo/data"
python -m budget_app budget list -data-dir "$demo/data"
```

### 8. 월별 결산 및 예산 초과 경고

```powershell
python -m budget_app summary -month 2026-01 -data-dir "$demo/data"
python -m budget_app summary -month 2026-01 -view compact -data-dir "$demo/data"
```

| 총수입 | 총지출 | 잔액 | 월 예산 | 사용률 | 초과액 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 300,000원 | 60,000원 | 240,000원 | 50,000원 | 120.0% | 10,000원 |

### 9. 식비를 35,000원으로 수정

**자동 입력으로 등록했다면** 3번에서 받은 `$foodId`를 사용합니다.

```powershell
python -m budget_app update -id $foodId -amount 35000 -data-dir "$demo/data"
```

**직접 등록했다면** 위 명령을 건너뛰고 5번 목록에서 식비의 `TX-`로 시작하는 전체 ID를 복사해 입력하세요.

```powershell
$foodId = Read-Host "식비 거래 ID"
python -m budget_app update -id $foodId -amount 35000 -data-dir "$demo/data"
```

**수정 결과 확인** · 총지출이 50,000원, 사용률이 100.0%가 되면서 초과 경고가 사라집니다.

```powershell
python -m budget_app summary -month 2026-01 -data-dir "$demo/data"
```

</details>

<details>
<summary><strong>10~12. 카테고리와 CSV</strong> · 삭제 보호와 중복 가져오기 확인</summary>

### 10. 카테고리 관리

```powershell
python -m budget_app category list -data-dir "$demo/data"
```

**직접 입력** · 추가와 삭제 질문에 모두 `hobby`를 입력합니다.

```powershell
python -m budget_app category add -data-dir "$demo/data"
python -m budget_app category list -data-dir "$demo/data"
python -m budget_app category remove -data-dir "$demo/data"
```

**자동 입력**

```powershell
"hobby" | python -m budget_app category add -data-dir "$demo/data"
python -m budget_app category list -data-dir "$demo/data"
"hobby" | python -m budget_app category remove -data-dir "$demo/data"
```

**삭제 보호 확인** · 식비 거래가 `food`를 사용 중이므로 삭제가 거절되고 종료 코드 `2`가 나오면 정상입니다.

```powershell
"food" | python -m budget_app category remove -data-dir "$demo/data"
$LASTEXITCODE
```

### 11. CSV 내보내기

```powershell
python -m budget_app export -month 2026-01 -out "$demo/report.csv" -data-dir "$demo/data"
Get-Content -LiteralPath "$demo/report.csv" -Encoding UTF8
```

헤더와 1월 거래 세 건을 확인합니다. 이미 `report.csv`가 있으면 덮어쓰지 않습니다.

### 12. CSV 가져오기와 중복 방지

원본 장부를 유지하기 위해 별도 폴더 `import-data`에서 확인합니다.

```powershell
python -m budget_app import -from "$demo/report.csv" -data-dir "$demo/import-data"
python -m budget_app list -data-dir "$demo/import-data"
python -m budget_app import -from "$demo/report.csv" -data-dir "$demo/import-data"
```

첫 번째 결과는 `imported=3, skipped=0`, 같은 파일을 다시 읽은 결과는 `imported=0, skipped=3`입니다.

</details>

<details>
<summary><strong>13~17. 보너스 미션과 거래 삭제</strong> · 반복 거래, 월말 보정, JSONL, ZIP 백업</summary>

### 13. 반복 거래 등록

**직접 입력** · `31`, `expense`, `rent`, `100000`, `월세`, `fixed`를 순서대로 입력합니다.

```powershell
python -m budget_app recurring add -data-dir "$demo/data"
```

**자동 입력**

```powershell
@'
31
expense
rent
100000
월세
fixed
'@ | python -m budget_app recurring add -data-dir "$demo/data"
```

**등록 결과 확인**

```powershell
python -m budget_app recurring list -data-dir "$demo/data"
```

### 14. 반복 거래 자동 생성 및 중복 방지

```powershell
python -m budget_app recurring generate -month 2026-02 -data-dir "$demo/data"
python -m budget_app recurring generate -month 2026-02 -data-dir "$demo/data"
python -m budget_app list -data-dir "$demo/data"
```

첫 실행은 `generated=1, skipped=0`, 두 번째는 `generated=0, skipped=1`입니다. 2월에는 31일이 없어 **2026-02-28**에 월세 한 건만 기록됩니다.

### 15. JSONL 데이터 저장 확인

```powershell
Get-ChildItem -LiteralPath "$demo/data" -Filter "*.jsonl"
Get-Content -LiteralPath "$demo/data/transactions.jsonl" -Encoding UTF8
```

거래·카테고리·예산·반복 규칙 파일 네 개와 한 줄에 거래 한 건씩 저장된 내용을 확인합니다.

### 16. ZIP 백업

```powershell
python -m budget_app backup -data-dir "$demo/data"
Get-ChildItem -LiteralPath "$demo/data/backups"
```

### 17. 교통비 거래 삭제

**자동 입력으로 등록했다면** 4번에서 받은 `$transportId`를 사용합니다.

```powershell
python -m budget_app delete -id $transportId -data-dir "$demo/data"
```

**직접 등록했다면** 위 명령을 건너뛰고 교통비의 전체 ID를 입력하세요.

```powershell
$transportId = Read-Host "교통비 거래 ID"
python -m budget_app delete -id $transportId -data-dir "$demo/data"
```

**삭제 결과 확인** · 교통비가 사라지고 1월 총지출은 35,000원이 됩니다.

```powershell
python -m budget_app list -data-dir "$demo/data"
python -m budget_app summary -month 2026-01 -data-dir "$demo/data"
```

</details>

<details>
<summary><strong>18~20. 안정성과 성능 검증</strong> · 오류, 자동화 테스트, 10만 건 벤치마크</summary>

### 18. 예외 처리

잘못된 월과 음수 금액을 각각 거절하고 오류 원인, 해결 힌트, 종료 코드 `2`를 표시하는지 확인합니다.

```powershell
python -m budget_app summary -month 2026-13 -data-dir "$demo/data"
$LASTEXITCODE
python -m budget_app update -id $foodId -amount -1000 -data-dir "$demo/data"
$LASTEXITCODE
```

### 19. 자동화 테스트

```powershell
python -m unittest discover -s tests -v
```

거래 등록·조회·수정·삭제, 재실행 후 데이터 유지, 입력 검증, CSV 교환, 반복 거래, 저장 원자성, 백업을 검사합니다. 마지막에 `OK`가 표시되는지 확인하세요.

### 20. 거래 10만 건 성능 벤치마크 (선택)

```powershell
python -m benchmarks.ledger -rows 100000 -repeat 3
```

시연 시간이 짧다면 [기존 실측 결과와 병목 분석](docs/benchmarks.md)을 열어 최신 20건 조회와 전체 태그 검색의 처리 범위, 스트리밍과 리스트의 메모리 차이를 비교하세요.

</details>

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
