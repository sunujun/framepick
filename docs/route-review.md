# 자동 탐색에서 검사 목적을 확인하는 방법

메뉴에서 특정 페이지로 이동한 뒤 메뉴가 접히는지 검사한다고 가정한다. AI가 메뉴를 열어 Escape를 눌렀다면 메뉴가 닫혔더라도 페이지 이동은 확인하지 못했다. 같은 동작을 반복해서 재현할 수 있어도 잘못된 회귀 테스트가 된다.

## 내 앱에서 확인하기

지금은 [경로 재탐색과 화면 대조](recovery.md)도 기본으로 켜져 있다. 이 문서의 단일 경로 검증을 재현하려면 해당 옵션만 끈다.

1. [실행 준비](discovery.md#내-앱에서-실행하기)를 마친 뒤 [새 탐색](http://127.0.0.1:4699/journeys.html)에서 **경로 자동 발견**을 선택한다.
2. **탐색 결과를 검사 목적과 따로 대조**를 켜고 로컬 테스트 서버와 화면 크기, 기대 결과를 입력한다. 예를 들어 “모바일 메뉴에서 요금 안내 링크를 선택하면 메뉴가 닫혀야 합니다”라고 쓴다.
3. 단계별 캡처에서 요청한 화면과 실제로 누른 항목을 확인한다. 조작이 일치하고 결함이 감지되면 [회귀 테스트](discovery.md)를 다운로드할 수 있다.
4. **대상 불일치**, **조작 방식 불일치**, **근거 부족**이면 자동 판정과 파일 생성을 보류한다. 보류는 정상 통과를 뜻하지 않는다. 실제로 의도한 경로였다면 **순서 지정**으로 검사하거나 목적 대조를 끄고 같은 조건으로 다시 실행한다. 이 설정은 새 탐색을 열 때마다 기본으로 돌아온다.

## 독립 검증에 쓰는 정보

- 실제 브라우저에 보낸 이벤트와 각 동작 직전의 포커스, 활성 영역, 요소 역할과 이름을 사용한다. 마지막 동작의 결과, 검사기의 결함 판정과 제안, 버전, 기준 경로, 정답을 검증 모델에 주지 않는다.
- 명시된 키와 실제 키가 다르거나 항목을 선택할 자리에 키 입력으로 끝났으면 경고를 보류한다. 입력란이 출발점으로 명시됐다면 실제 입력 포커스도 확인한다.
- 키가 명시되지 않은 경우 요청 문장만 읽어 목적지 이동, 닫기 버튼, 같은 토글 다시 사용 등의 조건을 먼저 찾는다. 이후 별도 요청에서 실제 경로를 대조한다. 명시된 키 입력이 확인된 사례는 조작 대상만 판단한다.
- 이름이 구분되는 같은 영역의 탭이 2~12개면 어떤 탭을 눌렀는지 숨기고 후보를 다시 고른다. 선택이 다르면 대상 불일치로 표시한다.
- 로컬 Qwen3-VL 4B를 탐색과 검증에 함께 사용한다. 요청별 문맥은 분리되며 추가 학습은 하지 않는다. 같은 모델이 두 번 비슷한 실수를 할 수 있다. 번역된 이름이나 모호한 버튼은 사람이 확인해야 한다. 숨겨진 요소의 가시성, 모달의 실제 열림 상태, 잘못된 초기 경로 선택은 이 검증만으로 해결되지 않는다.

## 비교와 재현

각 프로젝트를 운영 사이트와 분리해 로컬에 준비한다. 아래 그룹별 README에 원본 수정 커밋, 포트, 준비, 해시 확인과 서버 실행 방법을 기록했다.

| 묶음 | 프로젝트 자료 | 옵션 |
|---|---|---|
| 개발 중 검증 | [ANC 2B01과 Hillard Electric](../evaluation/discovery_cases/f/README.md), [JLJ Homepage](../evaluation/discovery_cases/g/README.md), [Okane App과 Ratna Jagadeesh](../evaluation/discovery_cases/h/README.md) | 없음 |
| 독립 검증 1 | [Hailey Device Repair](../evaluation/discovery_cases/i/README.md), [bylx.dev](../evaluation/discovery_cases/j/README.md) | `--holdout` |
| 독립 검증 2 | [Chris Son](../evaluation/discovery_cases/k/README.md), [Montucky Moonshine](../evaluation/discovery_cases/l/README.md), [LUMEN Gallery](../evaluation/discovery_cases/m/README.md) | `--additional` |

대상 그룹의 서버와 `./start-mlflow.sh`를 실행하고 저장소 루트에서 실행한다. 실제 측정을 새로 시작하는 명령이다.

```sh
export PYTHONPATH=. MLFLOW_DISABLE_TELEMETRY=true
node evaluation/discovery_reference.mjs --purpose --holdout
.venv/bin/python -m evaluation.route_benchmark --holdout
python3 -BS evaluation/verify_route_review.py "$(cat artifacts/purpose/id-holdout)"

node evaluation/discovery_reference.mjs --purpose --additional
.venv/bin/python -m evaluation.route_benchmark --additional
python3 -BS evaluation/verify_route_review.py "$(cat artifacts/purpose/id-additional)"

.venv/bin/python -m evaluation.route_summary
```

두 방식에서 동일한 목표 문장으로 각각 모델을 준비하고, 새 Chromium 환경에서 탐색한다. Playwright 테스트는 별도의 기준 순서와 대조하기 전에 생성한다. 로컬 MLflow의 `Framepick - UI discovery` 실험에서 실행별 부모와 두 하위 기록을 확인한다. 사용자 검사 원문과 캡처는 MLflow에 저장하지 않는다.

독립 검증 합산 시 프로젝트 중복, 모델 가중치, 추론 코드, 기존 결과 파일과 MLflow 기록을 확인한다. 두 묶음의 실제 건수와 시간을 더한다. 별도의 합산 기록에는 출처 실행 ID를 남긴다. 개발 중 본 과제는 합산하지 않는다.

- **결함 탐지율**은 전체 결함 중 기준 조작 경로에서 경고한 비율이다. 미도달과 보류 때문에 놓친 결함도 분모에 남는다.
- **오탐률**은 전체 정상 사례 중 경고가 나온 비율이다. 다른 조작으로 잘못 경고한 경우도 포함한다. 경고가 줄어도 판정한 사례 수가 적으면 해석에 주의한다.
- **회귀 테스트 재현 성공률**은 생성 파일 중 올바른 경로에서 알려진 결함을 재현하고, 같은 파일이 수정 전 실패·수정 후 통과한 비율이다. 실행 오류도 분모에 남긴다. 파일이 없으면 산출하지 않는다.
- **검증 시간**은 모델 준비, 브라우저 실행, 탐색, 캡처와 판정까지의 총합이다. 생성 및 양쪽 버전 재생을 포함한 시간도 기록한다. 사이트 준비, 기준값 확인과 MLflow 저장은 제외한다. 각 방식은 묶음당 한 차례 실행한다.
