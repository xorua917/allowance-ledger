# 나만의 용돈 기입장

수입과 지출을 기록하고 월별 예산과 비교하는 콘솔 가계부입니다. Python 3.10 이상에서 표준 라이브러리로 실행합니다.

## 실행하기

이 파일이 있는 폴더에서 실행합니다.

```sh
python -m budget_app -help
python -m budget_app add
python -m budget_app list -limit 5
python -m budget_app summary -month 2026-01
```

`add`는 날짜, 타입, 카테고리, 금액, 메모, 태그를 순서대로 묻고 저장한 거래 ID를 표시합니다. 처음에는 `food`, `transport`, `rent`, `salary`, `other`를 사용할 수 있습니다. 이미 존재하는 카테고리 파일이 비어 있으면 `category add`로 이름을 등록합니다.

옵션은 `-month`처럼 단일 하이픈으로 표기합니다. 미션 예제의 `--month`와 같은 이중 하이픈 표기도 동작합니다. 모든 하위 명령에서 `-help`를 사용할 수 있습니다.

## 명령 예시

| 기능 | 명령 |
| --- | --- |
| 최신 거래 5건 | `python -m budget_app list -limit 5` |
| 1월 식비에서 메모와 태그를 모두 검색 | `python -m budget_app search -from 2026-01-01 -to 2026-01-31 -category food -type expense -q 점심 -tag meal` |
| 거래의 금액과 메모 수정 | `python -m budget_app update -id TX-거래ID -amount 12000 -memo 점심` |
| 거래 삭제 | `python -m budget_app delete -id TX-거래ID` |
| 월 예산 설정·조회 | `python -m budget_app budget set -month 2026-01 -amount 100000` 또는 `python -m budget_app budget list` |
| 월별 잔액과 지출 상위 3개 카테고리 | `python -m budget_app summary -month 2026-01 -top 3` |
| 카테고리 등록·조회·삭제 | `python -m budget_app category add`, `category list`, `category remove` |
| 월별 CSV 내보내기 | `python -m budget_app export -out january.csv -month 2026-01` |
| 기간 지정 CSV 내보내기 | `python -m budget_app export -out first-week.csv -from 2026-01-01 -to 2026-01-07` |
| CSV 가져오기 | `python -m budget_app import -from january.csv` |
| 다른 저장 폴더 사용 | `python -m budget_app list -data-dir ./household` |

- `update`는 옵션 방식입니다. `list`나 `search`에 표시된 전체 ID를 사용하고 `-date`, `-type`, `-category`, `-amount`, `-memo`, `-tags` 중 바꿀 값만 지정합니다. 메모나 태그는 빈 문자열을 전달해 지울 수 있습니다. 카테고리는 쓰이는 거래나 반복 규칙이 있으면 삭제를 거부합니다.
- `list`는 기본 20건입니다. 같은 날짜는 나중에 추가된 순서로 표시하며 날짜를 옮긴 거래는 대상 날짜의 첫 위치에 들어갑니다. `search`는 지정한 조건을 모두 만족하는 거래를 최신순으로 표시합니다. 종료일도 검색 범위에 포함합니다.
- `summary`는 해당 월에 설정한 예산과 지출을 비교합니다. 예산과 지출이 같으면 사용률은 100.0%이고, 지출이 초과했을 때 초과 금액을 표시합니다. 종료 코드는 성공 0, 입력·저장 오류 2, 사용자 중단 130입니다.

## 저장 파일과 CSV

파일은 기본적으로 현재 작업 폴더의 `data/`에 생성됩니다. `-data-dir`은 다른 가계부를 열 때 사용합니다.

| JSONL 파일 | 한 줄에 저장하는 내용 |
| --- | --- |
| `transactions.jsonl` | 거래 ID, 날짜, 타입, 양수 정수 금액, 카테고리, 메모와 태그 배열 |
| `categories.jsonl` | 카테고리 이름 |
| `budgets.jsonl` | 월과 예산 금액 |
| `recurring.jsonl` | 월별 반복일, 금액, 타입과 카테고리, 메모·태그 |

CSV는 UTF-8과 헤더 행을 사용합니다. 메모나 태그에 쉼표가 들어 있으면 CSV 규칙에 따라 큰따옴표로 감쌉니다.

| 열 | 필수 | 형식 |
| --- | --- | --- |
| `date` | 예 | `YYYY-MM-DD` |
| `type` | 예 | `income` 또는 `expense` |
| `category` | 예 | 등록된 카테고리 |
| `amount` | 예 | 0보다 큰 정수 |
| `memo` | 선택 | 텍스트 |
| `tags` | 선택 | 쉼표로 구분한 태그 |

```csv
date,type,category,amount,memo,tags
2026-01-15,expense,food,15000,점심,"meal,work"
```

내보내기는 월 또는 시작일과 종료일을 요구하며 기존 경로의 파일을 보존합니다. 가져오기는 전체 CSV의 형식과 카테고리를 검증한 뒤 한 번에 반영합니다. 같은 파일 바이트를 다시 가져오면 남아 있는 행은 건너뛰고 `skipped`에 집계합니다. 파일 내용을 바꾸면 별도 가져오기로 처리합니다.

## 백업과 반복 거래

- `python -m budget_app backup`은 `data/backups/`에 UTC 타임스탬프가 들어간 ZIP을 만듭니다. 백업을 확인하려면 새 폴더에 압축을 풀고 `python -m budget_app list -data-dir <새 폴더>`를 실행합니다.
- `python -m budget_app recurring add`로 매월 반복할 거래를 등록합니다. `python -m budget_app recurring generate -month 2026-02`로 대상 월에 반영합니다. 해당 월에 없는 날짜는 말일을 사용하고, 같은 규칙과 월의 이미 기록된 거래는 건너뜁니다.

## 코드와 검증

`models.py`는 거래와 검증 규칙, `storage.py`는 JSONL과 파일 잠금, `service.py`는 가계부 동작, `cli.py`는 명령과 입력을 담당합니다. `reporting.py`는 한글의 표시 너비를 고려해 표를 정렬하고, `csv_io.py`는 CSV 변환과 가져오기 검증을 담당합니다.

거래 파일을 날짜 내림차순으로 유지해 조회·검색·요약·내보내기에서 `yield`로 한 줄씩 처리합니다. 수정·삭제·가져오기는 임시 파일을 디스크에 기록한 뒤 기존 파일을 원자적으로 교체합니다. 같은 저장 폴더에 대한 작업은 파일 잠금으로 직렬화합니다. CLI에 적용된 오류 처리 데코레이터는 원인과 해결 힌트를 출력합니다.

```sh
python -m unittest discover -s tests -v
```
