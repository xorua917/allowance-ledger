# 실행 검증 기록

[README](../README.md) · [동료평가 16문항](peer-review-guide.md) · [설계와 제약](engineering.md) · [성능 원본과 해석](benchmarks.md)

## 실행 환경과 결과

Windows 11 x64에서 가상 거래와 임시 장부만 사용했습니다. CPython 3.12.14로 기준선과 최종본을 검증하고, CPython 3.10.11에서도 최종본을 직접 실행했습니다. 런타임은 표준 라이브러리만 사용합니다.

| 대상 | 통과 | 실패·오류 | 확인한 범위 |
| --- | ---: | ---: | --- |
| [작업 전 원격 main](https://github.com/xorua917/allowance-ledger/commit/184959bfb059ea61d52c155de6314946935b6943) | 24 | 0 | 기존 명령, 오류, CSV, 저장·보너스 |
| [개선 브랜치 통합 직후](https://github.com/xorua917/allowance-ledger/commit/c54b74b104ec2f7ab58817f4407a95827376e1b4) | 31 | 0 | Compact 및 출력 비교 7개 포함 |
| 수정 후 3.12.14 | 45 | 0 | 기존 31개와 [무결성 검사 14개](../tests/test_integrity.py) |
| 수정 후 3.10.11 | 45 | 0 | 같은 테스트, 실제 CLI 자식 프로세스 포함 |

처음에 `feature/visual-refinement`에서 작업 트리는 깨끗했습니다. 로컬 `main`의 `ed1395f`는 원격과 이력이 달랐지만 파일 트리는 같아 별도 로컬 브랜치에 보존했습니다. 원격 `main`을 기준으로 [개선 커밋 두 개](https://github.com/xorua917/allowance-ledger/compare/184959b...c54b74b)의 이력을 그대로 통합했습니다. 당시 네이토가 실제로 검사한 커밋은 확인되지 않았습니다.

```sh
python -m unittest discover -s tests -v
python scripts/demo.py
python scripts/demo.py --step
```

**[시연](../scripts/demo.py)** · 자동 모드 두 버전과 단계별 모드 3.12에서 각각 22/22를 통과했습니다. 한 차례에 실제 명령을 33회 실행했습니다. 30회는 성공(0), 사용 중인 카테고리 삭제·불량 CSV·잘못된 날짜는 의도한 거절(2)이었습니다. 별도로 두 번째 단계의 하위 명령 실패를 주입했을 때 시연이 `FAIL 02`를 출력하고 1로 끝났습니다.

| 시연 | 검증한 실제 결과 |
| --- | --- |
| 01~09 | 네 JSONL 생성, 등록한 교재 카테고리로 검색. 수입 300,000원, 지출 60,000원, 예산 50,000원으로 120.0%·10,000원 초과 |
| 10~13 | 지출을 동일 ID로 45,000원으로 수정, 수입 삭제, 교재 삭제 거부, 미사용 other 삭제 |
| 14~19 | 교재비 한 행을 UTF-8로 내보냄. 새 입금 파일 반영 1건 → 재가져오기 0건·제외 1건 → 혼합 배치 0건. 재조회 시 잔액 255,000원·사용률 90.0% |
| 20~22 | ZIP 검사와 네 파일 바이트 일치, 31일 규칙이 2월 28일에 한 번 생성됨. 표준 표와 44칸 Compact에서 금액·전체 ID·요약 일치 |

## 코드 품질

`c54b74b`와 수정본의 `budget_app` 패키지 8개 파일을 같은 기준으로 측정했습니다. 테스트와 벤치마크는 실행 코드 지표의 분모에서 제외했습니다.

| 지표 | 수정 전 | 수정 후 | 변화 |
| --- | ---: | ---: | --- |
| Radon 최대 함수·메서드 순환 복잡도 | 18 | 10 | −8 |
| 복잡도 10 초과 | 5 | 0 | −5 |
| 연속 6줄 이상 완전 중복 | 0 / 924줄 | 0 / 1,006줄 | 0% 유지 |
| Ruff 지정 규칙 | 2 | 0 | B008 2건 해결 |
| mypy Windows, Python 3.10 대상 | 11 | 0 | −11 |
| 구문 커버리지 | 823 / 863 (95.4%) | 915 / 938 (97.5%) | +2.1%p |
| 통과한 테스트 | 31 | 45 | +14 |
| 플랫폼 품질 점수·코드 스멜 수 | 미확인 | 미확인 | 로컬 도구와 산식이 다를 수 있음 |

| 함수 | 전 → 후 | 분리한 책임 |
| --- | --- | --- |
| `display_units` | 18 → 5 | 표시 단위 결합 판정과 폭 계산을 `joins_unit`, `unit_width`로 나눠 기본 표와 Compact 모두에서 사용 |
| `BudgetService.entries` | 13 → 9 | 메모 부분 일치와 태그 전체 일치를 `matches_text`에서 처리 |
| `csv_rows` | 12 → 8 | 물리 행 디코딩, 값 검증, 임시 DB 적재를 각각 분리 |
| `wrap_cells` | 12 → 10 | 공백 폭과 단어 단위 분기 정리 |
| `compact_entry_lines` | 11 → 8 | 부호·금액·선택 메모와 태그를 `compact_details`로 분리 |

**측정 방법** · Radon 6.0.1의 `cc_visit` 결과에서 함수와 메서드만 집계합니다. 중복은 파일 경로순으로 돌며 빈 줄·주석 전용 줄을 제외하고 양끝 공백을 지운 연속 6줄을 한 줄씩 이동해 비교했습니다. 이미 등장한 묶음의 두 번째 이후 위치만 파일별로 합집합을 구합니다. 변수명이 바뀐 유사 로직은 세지 않습니다.

```sh
python -m radon cc -s budget_app
ruff check --target-version py310 --select E4,E7,E9,F,B,C4,SIM budget_app
python -m mypy --python-version 3.10 budget_app
python -m mypy --python-version 3.10 --check-untyped-defs budget_app tests scripts benchmarks
```

Ruff 0.17.8과 mypy 2.5.0을 개발 환경에서 사용했습니다. 수정 후에는 테스트·스크립트·벤치마크까지 14개 Python 파일에서도 위 Ruff 규칙과 mypy 검사를 통과했습니다. `--platform linux` 검사도 통과했습니다. Linux·macOS의 실제 파일 잠금은 미검증입니다.

Coverage.py 7.18.0은 `source = budget_app`과 `parallel = True`로 설정했습니다. 별도 측정 환경에서 `COVERAGE_PROCESS_START`로 설정 파일을 지정하고 `sitecustomize.py`에서 `coverage.process_startup()`을 호출해 자식 CLI 실행도 측정했습니다. 테스트 뒤 시작 설정을 해제하고 `coverage combine`과 `coverage report`로 합쳤습니다. 최종 모듈별 구문 커버리지는 모델 94%, 저장소 96%, CSV 97%, CLI 98%, 서비스와 출력 각 99%입니다. 분기 커버리지는 측정하지 않았습니다.

## 파일과 오류

| 방법 | 확인한 상황과 판정 | 근거 |
| --- | --- | --- |
| 실제 파일과 프로세스 | 없는 ID·미등록 카테고리·잘못된 변경을 거부했습니다. 두 프로세스에서 동시에 추가한 서로 다른 ID가 모두 남았습니다. | [잘못된 수정](../tests/test_integrity.py#L57) · [동시 추가](../tests/test_budget_app.py#L217) |
| 실제 경로와 잠금 | 일반 파일을 저장 폴더로 지정하면 오류와 힌트를 냈습니다. 실제 잠금을 먼저 잡고 테스트에서만 대기 한도를 0.02초로 줄여 재획득 실패를 확인했습니다. | [경로와 경쟁](../tests/test_integrity.py#L146) |
| 실제 손상 파일 | 잘못된 JSON·객체가 아닌 값·잘못된 UTF-8·중복 대상 ID·정렬 위반을 포함한 원본을 수정하거나 삭제하지 않았습니다. | [손상된 뒷부분](../tests/test_integrity.py#L73) |
| 실제 불량 CSV | 누락·중복 헤더, 잘린 열·추가 열, 잘못된 인코딩·따옴표, 날짜·종류·카테고리·금액 오류를 14개 입력으로 검사했습니다. 음수·0·소수를 각각 거부했습니다. | [혼합 배치](../tests/test_integrity.py#L155) |
| 실제 CSV 왕복 | 필수 네 열만 선언한 파일과 BOM, 한글, 따옴표, 쉼표, 줄바꿈을 포함한 파일을 확인했습니다. 기존 출력 경로에 재시도해도 바이트가 같습니다. | [필수 열](../tests/test_budget_app.py#L273) · [왕복](../tests/test_integrity.py#L189) |
| 장애 주입 | 임시 파일 write, fsync, os.replace를 각각 실패시켜 수정·삭제·가져오기 9가지 조합을 검사했습니다. 교체 오류 안내는 결과를 미확인으로 구분합니다. | [실패 주입](../tests/test_integrity.py#L117) |
| 지연 조회와 중단 | 뒷부분이 깨진 파일에서 목록 제한과 날짜 경계가 작동했습니다. 출력 예외 후 다시 잠금을 얻었고, KeyboardInterrupt를 주입하면 130이 반환됐습니다. | [부분 순회](../tests/test_integrity.py#L210) · [중단](../tests/test_integrity.py#L243) |

실패 전후에 [`assert_clean`](../tests/test_integrity.py#L39)으로 네 파일의 바이트, 잔여 임시 파일과 CSV 폴더, 잠금 재획득을 검사했습니다. 가상 디스크 오류 실험에서 OS 장애 자체를 일으키지 않았습니다. 디렉터리 동기화나 갑작스러운 전원 차단 복구까지 실증한 범위는 아닙니다.

**수정 과정에서 재현한 문제** · 기준 버전에서 2월 반복 거래를 3월로 옮긴 후 다시 생성하니 같은 ID가 두 건 생겼습니다. 현재는 [전체 월에서 ID를 검사](../tests/test_integrity.py#L99)합니다. 여섯 열을 선언하고 네 값만 제공한 행도 이전에는 들어갔으나 이제 거부합니다. Windows에서 쓰기 실패 예외가 읽기 핸들을 붙잡는 경우도 재현해 원본 입력을 명시적으로 닫고 `stream.closed`를 확인했습니다.

## 타입 실험

[`TransactionPatch`](../budget_app/models.py)와 [`BudgetService.update`](../budget_app/service.py#L107)를 사용하는 아래 예제를 제품 밖의 두 임시 파일에서 검사했습니다. 각각 `python -m mypy --python-version 3.10`에 파일 경로를 전달했습니다.

```python
from budget_app.models import Transaction
from budget_app.service import BudgetService

def change_amount(service: BudgetService, entry: Transaction, amount: int) -> None:
    service.update(entry.id, {"amount": amount})

def edit(service: BudgetService, entry: Transaction) -> None:
    change_amount(service, entry, 12000)
```

| 마지막 인자 | 실제 검사 결과 |
| --- | --- |
| `12000` | `Success: no issues found in 1 source file` |
| `"12000"` | `Argument 3 to "change_amount" has incompatible type "str"; expected "int" [arg-type]` |

검사기는 호출자가 정수로 변환하지 않은 값을 넘기는 실수를 발견했습니다. 실행 중 사용자가 입력하는 값은 문자열이므로 CLI와 CSV에서 `positive_integer`가 양수 여부를 확인하고 정수로 변환합니다. 타입 힌트만으로 금액이 양수인지 검증할 수는 없습니다.

## 성능과 평가 범위

[10만 건 측정](benchmarks.md)에서 메모 수정은 1,115.94 → 841.14ms, 전체 검색은 404.55 → 452.86ms, 대량 CSV 입력은 2,675.39 → 3,130.81ms였습니다. 수정 후 Python 할당 피크는 순차 소비 27,057바이트, 전체 리스트 45,574,219바이트입니다.

[동료평가 16문항](peer-review-guide.md)과 [보너스 네 항목](peer-review-guide.md#보너스-확인)은 코드·실행·설명 근거를 자체 확인했습니다. 네이토 공식 사전평가와 플랫폼 보너스 크레딧은 확인하지 않았습니다.
