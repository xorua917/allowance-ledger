# 동료평가 가이드

[빠른 시작](../README.md#빠른-시작) · [실행 검증](verification.md) · [설계](engineering.md) · [10만 건 실측](benchmarks.md)

## 진행 방법

저장소 루트에서 `python scripts/demo.py --step`을 실행하고 Enter로 진행합니다. 자동 시연은 `python scripts/demo.py`입니다. 임시 장부를 사용하고 종료 시 정리합니다. 각 단계에서 실제 명령, 입력, 출력, 예상 종료 코드와 실측 코드를 비교합니다. **오류를 기대하는 단계는 올바르게 거절해야 통과**합니다.

| 확인 순서 | 관찰할 결과 |
| --- | --- |
| 01~09 | 빈 장부에 수입과 지출을 넣고 120% 예산 경고 확인 |
| 10~13 | 같은 ID로 수정하고 삭제한 뒤 사용 중인 카테고리 보호 확인 |
| 14~19 | CSV 교환, 중복 제외, 오류 행 거부, 재실행과 종료 코드 확인 |
| 20~22 | ZIP 내용 대조, 반복 생성, 출력 모드 비교 |

시연 뒤에 파일 오류와 성능을 더 확인하려면 다음 명령을 실행합니다. 10만 건 실험은 별도 임시 공간을 사용하고 시연 시간에 포함되지 않습니다.

```sh
python -m unittest discover -s tests -p test_integrity.py -v
python -m benchmarks.ledger --rows 100000 --repeat 3
```

## 항목별 확인

[01](#e-01) · [02](#e-02) · [03](#e-03) · [04](#e-04) · [05](#e-05) · [06](#e-06) · [07](#e-07) · [08](#e-08) · [09](#e-09) · [10](#e-10) · [11](#e-11) · [12](#e-12) · [13](#e-13) · [14](#e-14) · [15](#e-15) · [16](#e-16)

[실행 기록](verification.md)을 기준으로 정리한 **자체 점검**입니다. 설명 문항은 아래 설계 이유와 코드를 보고 평가자에게 직접 설명해 보세요.

### E-01

**add/list/search/summary/export/import/update/delete가 요구사항대로 동작하는가?**

[`BudgetService.add · entries · update · delete · summary · export_file · import_file`](../budget_app/service.py#L52) · 명령을 같은 서비스에 모아 입력 경로가 달라도 같은 장부 규칙을 적용합니다.

- **확인** 04~11에서 수입과 지출을 조회하고 수정 전후 ID와 금액을 비교합니다. 14~16에서 CSV 건수를 봅니다.
- **자체 PASS** · [날짜 수정과 ID 유지](../tests/test_budget_app.py#L184) · [설계 근거](engineering.md#명령-참조) · [검증 기록](verification.md#실행-환경과-결과)

### E-02

**프로그램 재실행 후에도 거래/카테고리/예산 데이터가 유지되는가? 저장 파일이 3개 이상 존재하는가?**

[`LedgerStore.session`](../budget_app/storage.py#L129) · 명령마다 같은 폴더를 열고 없는 파일만 만듭니다. 기존 파일을 매번 초기화하면 다음 실행에 값이 남지 않습니다.

- **확인** 02의 네 JSONL 이름을 확인하고 18에서 별도 프로세스로 교재비·교재·50,000원 예산을 다시 조회합니다.
- **자체 PASS** · [프로세스 간 보존](../tests/test_budget_app.py#L92) · [설계 근거](engineering.md#저장-규격) · [검증 기록](verification.md#실행-환경과-결과)

### E-03

**category add/list/remove가 정상 동작하는가? 사용 중인 카테고리 삭제가 적절하게 처리되는가?**

[`add_category · categories · remove_category`](../budget_app/service.py#L138) · 삭제 검사와 저장을 한 잠금 안에서 실행합니다. 거래가 없어도 반복 규칙이 참조하면 향후 생성에 필요합니다.

- **확인** 03에서 교재를 추가하고 12~13에서 교재 삭제 거부와 other 삭제 성공을 비교합니다. 반복 규칙만 참조하는 경우는 아래 테스트로 확인합니다.
- **자체 PASS** · [반복 참조 보호](../tests/test_integrity.py#L99) · [설계 근거](engineering.md#저장-규격) · [검증 기록](verification.md#실행-환경과-결과)

### E-04

**budget set이 저장되며 summary에서 예산 사용률 및 초과 여부가 출력되는가?**

[`set_budget · budgets · summary`](../budget_app/service.py#L161) · 월 지출 합계를 예산으로 나눈 값을 reporting.budget_usage에서 정수 연산으로 한 자리까지 반올림합니다. 경고는 원 단위 지출이 예산을 넘을 때만 냅니다.

- **확인** 08~09에서 60,000원 지출과 50,000원 예산의 120.0% 및 초과액을 확인합니다. 18에서 수정 후 90.0%로 바뀝니다.
- **자체 PASS** · [정확히 100%와 초과](../tests/test_compact_view.py#L108) · [설계 근거](engineering.md#출력-모드) · [검증 기록](verification.md#실행-환경과-결과)

### E-05

**import/export가 명시된 CSV 스키마, UTF-8, 헤더 및 컬럼 규칙에 맞게 동작하는가?**

[`csv_rows · parse_csv_entry · export_csv`](../budget_app/csv_io.py#L73) · 필수 헤더 네 개를 이름으로 찾고 선언된 모든 열 수를 검증합니다. BOM은 읽을 때 제거하고 인용된 한글·쉼표·줄바꿈은 보존합니다.

- **확인** 14에서 헤더와 쉼표가 있는 메모를 확인하고 15에서 BOM 입력을 가져옵니다. 내보내기는 BOM을 쓰지 않습니다.
- **자체 PASS** · [UTF-8 왕복과 기존 파일 보호](../tests/test_integrity.py#L189) · [설계 근거](engineering.md#csv-가져오기와-롤백) · [검증 기록](verification.md#파일과-오류)

### E-06

**잘못된 입력 및 파일 오류에서 스택트레이스 없이 오류 메시지와 해결 힌트를 출력하는가?**

[`LedgerParser.error · cli_errors · report_error`](../budget_app/cli.py#L39) · 예상 입력·파일 실패를 표준 오류로 모아 사용자에게 다음 행동을 안내하고, 정상 출력을 별도 파이프로 처리할 수 있게 합니다.

- **확인** 17·19에서 오류 위치, 원인, 힌트와 Traceback 부재를 확인합니다. 파일 경로에 일반 파일을 주는 테스트도 봅니다.
- **자체 PASS** · [잘못된 경로와 잠금](../tests/test_integrity.py#L146) · [설계 근거](engineering.md#오류와-종료-코드) · [검증 기록](verification.md#파일과-오류)

### E-07

**오류 상황에서 종료 코드가 0이 아님을 확인할 수 있는가?**

[`main · __main__.py의 SystemExit`](../budget_app/cli.py#L293) · 데코레이터가 상태를 반환하고 프로세스가 그 값으로 종료합니다. 호출 스크립트가 출력 문구 해석 없이 중단할 수 있습니다.

- **확인** 12·17·19의 실제 exit 2와 정상 명령의 exit 0을 비교합니다. 130은 KeyboardInterrupt 주입으로 별도 확인합니다.
- **자체 PASS** · [중단과 내부 오류](../tests/test_integrity.py#L243) · [설계 근거](engineering.md#오류와-종료-코드) · [검증 기록](verification.md#파일과-오류)

### E-08

**코드가 3개 이상의 모듈로 분리되어 있고 각 모듈의 책임을 어떻게 나눴는지 설명할 수 있는가?**

[`parser_for_ledger · main · show_entries`](../budget_app/cli.py#L242) · cli가 입력과 명령 선택, models가 값 검증, service가 업무 규칙, storage가 파일, csv_io가 교환, reporting이 표시를 맡습니다. 출력 변경이 저장 형식에 전파되지 않습니다.

- **확인** 22에서 같은 거래와 요약의 출력을 바꾸고, 두 모드가 동일한 조회 경로를 쓰는지 따라갑니다.
- **자체 PASS** · [모듈·표준 라이브러리·타입](../tests/test_budget_app.py#L329) · [설계 근거](engineering.md#명령-한-건이-처리되는-경로) · [검증 기록](verification.md#실행-환경과-결과)

### E-09

**최소 2개 이상의 클래스에 부여한 책임 경계를 어떻게 정했는지 설명할 수 있는가?**

[`Transaction · BudgetService · LedgerStore · RecurringRule · Summary`](../budget_app/service.py#L45) · 거래와 반복 규칙은 값, 서비스는 삭제 가능 여부와 월별 합계, 저장소는 파일 교체를 담당합니다. Summary를 따로 반환해야 출력별 재집계를 피할 수 있습니다.

- **확인** 12에서 서비스가 참조를 발견하면 저장소 쓰기가 일어나지 않는 이유를 설명하고, 21에서 규칙과 실제 날짜의 차이를 확인합니다.
- **자체 PASS** · [카테고리 참조 검사](../tests/test_budget_app.py#L247) · [설계 근거](engineering.md#클래스-경계와-타입) · [검증 기록](verification.md#실행-환경과-결과)

### E-10

**파일 기반 update/delete를 어떻게 안전하게 처리했는지 설명할 수 있는가?**

[`lock_file · atomic_target · BudgetService.rewrite`](../budget_app/storage.py#L31) · 잠금 안에서 대상과 중복을 검사하며 새 파일을 작성합니다. 닫기와 fsync를 마쳐야 원본을 교체하므로 실패한 중간 내용이 노출되지 않습니다.

- **확인** 10~11의 수정·삭제를 확인합니다. 추가로 아래 장애 테스트에서 쓰기, fsync, 교체 오류를 각각 주입해 원본과 임시본을 대조합니다.
- **자체 PASS** · [세 단계 실패 주입](../tests/test_integrity.py#L117) · [설계 근거](engineering.md#스트리밍과-원자적-갱신) · [검증 기록](verification.md#파일과-오류)

### E-11

**list/search를 제너레이터로 스트리밍 처리한 방식을 어떻게 구현했고 왜 유리한지 설명할 수 있는가?**

[`read_rows → transactions → entries → islice → show_entries`](../budget_app/service.py#L63) · 한 줄씩 복원하고 조건을 통과한 거래만 전달합니다. N건이나 시작일 경계에서 멈추고 closing으로 잠금을 풀어 메모리와 읽기 범위를 줄입니다.

- **확인** 06~07·22의 목록과 검색을 봅니다. 손상 행 앞에서 멈추는 테스트에서 범위를 넓힐 때만 3행 오류가 나는지 비교합니다.
- **자체 PASS** · [지연 평가와 조기 종료](../tests/test_integrity.py#L210) · [설계 근거](engineering.md#스트리밍과-원자적-갱신) · [검증 기록](verification.md#파일과-오류)

### E-12

**데코레이터로 분리한 공통 기능이 무엇이며 왜 분리가 필요했는지 설명할 수 있는가?**

[`@cli_errors · @wraps`](../budget_app/cli.py#L39) · 데코레이터 한 곳에서 여러 명령의 예외를 같은 출력과 종료 코드로 바꿉니다. wraps로 원래 이름과 문서를 보존하고 예상 밖의 내부 오류는 전파합니다.

- **확인** 12와 19에서 서로 다른 오류가 같은 형식으로 출력되는지 보고, 테스트에서 감싼 함수의 이름과 문서를 확인합니다.
- **자체 PASS** · [메타데이터와 예외 전파](../tests/test_integrity.py#L243) · [설계 근거](engineering.md#오류와-종료-코드) · [검증 기록](verification.md#파일과-오류)

### E-13

**타입 힌트를 적용해 얻는 이점을 실제 코드 예로 어떻게 확인했고 왜 도움이 되는지 설명할 수 있는가?**

[`TransactionPatch · EntryType · BudgetService.update`](../budget_app/models.py#L135) · TypedDict는 수정 가능한 키와 값 타입을 지정합니다. 실행 전 문자열 금액 전달을 찾고, CLI에서는 positive_integer가 사용자 입력을 별도로 검사합니다.

- **확인** 10의 금액 수정과 17의 금액 검증을 비교합니다. [타입 실험](verification.md#타입-실험)의 마지막 인자를 정수와 문자열로 바꿔 검사합니다.
- **자체 PASS** · [실제 타입 힌트](../tests/test_budget_app.py#L329) · [설계 근거](engineering.md#클래스-경계와-타입) · [검증 기록](verification.md#타입-실험)

### E-14

**JSONL과 CSV 중 선택한 저장 포맷의 장단점을 비교하고 왜 그 포맷을 택했는지 설명할 수 있는가?**

[`read_rows · Transaction.to_record · export_csv`](../budget_app/storage.py#L93) · JSONL은 금액과 태그 배열을 유지하며 행별로 복원할 수 있습니다. 키를 반복하는 공간 비용이 있습니다. CSV는 교환이 쉽고 인용 처리와 타입 복원이 필요합니다.

- **확인** 02에서 파일 구성을 확인하고 14의 내보낸 쉼표 포함 메모·태그를 JSONL의 배열 구조와 비교합니다.
- **자체 PASS** · [CSV와 JSONL 왕복](../tests/test_budget_app.py#L258) · [설계 근거](engineering.md#jsonl과-csv) · [검증 기록](verification.md#실행-환경과-결과)

### E-15

**거래가 10만 건으로 늘어날 경우 현재 구조의 병목이 어디이며 어떻게 개선할지 설명할 수 있는가?**

[`benchmark · profile_hotspots · build_index`](../benchmarks/ledger.py#L1) · 최신 20건은 일찍 끝나지만 전체 태그 검색은 10만 건을 복원합니다. ID 조회용 색인은 구축·갱신 비용과 상세 조회를 함께 따져야 합니다.

- **확인** 시연과 별도로 아래 성능 명령을 실행합니다. 수정본의 1회 순회와 색인 구축 비용을 표에서 확인합니다.
- **자체 PASS** · [수정 시 단일 순회](../tests/test_integrity.py#L93) · [성능 보고서](benchmarks.md) · [검증 기록](verification.md#실행-환경과-결과)

### E-16

**import CSV에 일부 깨진 행이 섞일 경우 부분 성공, 롤백, 리포트 등의 관점에서 어떻게 사용자 신뢰를 지킬지 설명할 수 있는가?**

[`import_csv · stage_rows · atomic_target`](../budget_app/csv_io.py#L107) · 일부만 반영하면 월 합계가 틀릴 수 있어 모든 행과 기존 ID를 확인한 뒤 한 번만 교체합니다. 오류 단계에 따라 0건과 반영 미확인을 구별합니다.

- **확인** 15~17에서 정상 1건, 중복 제외 1건, 오류 0건 순으로 확인합니다. 잘못된 3행 앞의 정상 행도 반영되지 않고 네 파일이 일치합니다.
- **자체 PASS** · [혼합 배치 거부](../tests/test_integrity.py#L155) · [설계 근거](engineering.md#csv-가져오기와-롤백) · [검증 기록](verification.md#파일과-오류)

## 보너스 확인

| 항목 | 평가자가 확인할 내용 | 검증 근거 |
| --- | --- | --- |
| R-021 백업 | 20에서 UTC 이름, ZIP 손상 검사와 네 원본 파일 대조 | [내용 비교](../tests/test_integrity.py#L189) |
| R-022 반복 | 21에서 31일을 2월 28일로 조정하고 두 번째 생성을 건너뜁니다. 윤년에는 29일입니다. | [윤년](../tests/test_budget_app.py#L311) · [다른 달로 이동한 거래](../tests/test_integrity.py#L99) |
| R-023 표 정렬 | 22에서 표준 표의 구분선과 Compact의 한글·금액·전체 ID를 봅니다. | [32칸과 이모지](../tests/test_compact_view.py#L87) |
| R-024 원자적 저장 | 17의 바이트 대조와 별도로 E-10에서 교체 직전과 교체 시점 실패를 검사합니다. | [쓰기·동기화·교체](../tests/test_integrity.py#L117) |
