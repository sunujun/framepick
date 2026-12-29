# 검사 계획과 브라우저 판정

[기능 검사 열기](http://127.0.0.1:4699/journeys.html?mode=functional) · [실행 이력](http://127.0.0.1:4699/journeys.html)

## 내 개발 서버에서 써 보기

1. Framepick 루트에서 `./start.sh`로 로컬 서버를 시작한다. 이미 실행 중이면 기존 서버를 사용한다. 로컬 Qwen 4B와 Playwright Chromium이 필요하다.
2. AI 연속 탐색의 **새 탐색 → 기능 검사**에서 로컬 주소, 화면 크기, 검사할 동작과 기대 결과를 입력한다. 동작은 최대 6개, 확인할 조건은 최대 4개다. 목록의 개수가 중요하면 정확한 숫자와 대상을 함께 적는다.
3. 결과 화면에서 **AI가 세운 계획**에 입력값과 기대 조건이 빠지지 않았는지 확인한다. **Playwright 검증 결과**에서 실제 관찰값과 시도별 화면을 확인한다. 미판정은 통과로 간주하지 않는다.
4. 결함 경고가 있으면 테스트를 내려받는다. 같은 버전에서 경고가 재현돼도 수정본에서 직접 통과를 확인해야 한다. 모델 없이 Framepick 루트에서 실행할 수 있다.

```sh
FRAMEPICK_QA_URL=http://127.0.0.1:3000/ node --test ~/Downloads/001-regression.mjs
```

이전 회귀용 서버가 켜져 있으면 데스크톱에서 `http://127.0.0.1:5532/resources/design/index.html`을 열고 아래 목표를 사용할 수 있다. 수정본은 같은 경로의 5533 포트다.

> Select Scroll in the effect library. The grid should display only the 17 Scroll effects.

검사에는 개인 정보나 비밀 값이 없는 로컬 테스트 앱만 사용한다. 외부 요청, WebSocket 및 쓰기 메서드를 막지만 브라우저 클릭은 실제로 발생한다. GET 요청으로 데이터를 변경하는 개발 서버에는 연결하지 않는다. 저장된 화면, 목표와 테스트 파일에는 입력한 내용이 남을 수 있다.

## 각 단계에서 확인하는 것

- [검사 계획](../functional.py)에서는 첫 화면에서 수집한 컨트롤의 이름, 종류, 상위 영역, 선택지와 목표를 로컬 Qwen에 전달한다. 모델 응답은 동작과 기대 조건으로 제한한다. 응답을 코드로 실행하지 않는다. 임의의 입력, 허용하지 않은 조작, 목표에 없는 개수 등을 걸러낸다.
- [브라우저 실행](../audit/functional.mjs)은 단계마다 실제 페이지에서 대상을 다시 찾는다. 클릭, 텍스트 입력, 네이티브 선택, 제한된 키 입력과 대기를 수행한다. 후보를 하나로 좁히지 못하면 판정을 보류한다.
- [결과 검사](../audit/functional-checks.mjs)는 화면에서 보이는 항목, 텍스트, 유효성, 포커스, 선택 상태, 수량, 로딩 표시 등을 읽는다. 검사값이 안정되는지 다시 관찰한다. 하나라도 실패하면 경고한다. 실패가 없고 확인하지 못한 조건이 있으면 보류한다. 남은 모든 조건이 통과하면 정상으로 판정한다.
- 첫 시도에서 결론을 내리지 못하면 화면을 초기화하고 원인과 함께 한 번 더 계획을 요청한다. 모델이 잘못된 조건을 선택한 채 실행까지 완료하면 재시도가 일어나지 않을 수 있다. 회귀 테스트는 같은 조건을 재생하므로 처음의 해석 오류도 반복할 수 있다.

## 이전 36건의 회귀 테스트

[회귀 테스트](../tests/functional-regression.mjs)는 기준 조작과 독립 판정 코드를 고정했다. 버전마다 새 브라우저 컨텍스트에서 실행한다. 36개 사례의 수정 전 실패와 수정 후 통과를 각각 검사한다. 이 검사는 모델 성능을 측정하지 않는다.

최초 준비 시에만 각 그룹의 `demo.py prepare`로 공개 원본을 확보한다. 이후에는 `check`로 스냅샷 해시를 확인할 수 있다. 각 그룹 서버는 별도 터미널에서 실행하고 기존 서버가 있으면 중복 실행하지 않는다.

```sh
python3 evaluation/discovery_cases/aq/demo.py serve
python3 evaluation/discovery_cases/ar/demo.py serve
python3 evaluation/discovery_cases/as/demo.py serve
python3 evaluation/discovery_cases/at/demo.py serve
python3 evaluation/discovery_cases/au/demo.py serve
```

```sh
node tests/functional-regression.mjs --list
node tests/functional-regression.mjs cart-count
node tests/functional-regression.mjs
```

## 신규 33건과 별도 비교

[폼 입력과 데이터 변경](../evaluation/discovery_cases/av/README.md), [필터](../evaluation/discovery_cases/aw/README.md), [비동기 로딩과 상태 변경](../evaluation/discovery_cases/ax/README.md)에서 수정 전과 수정 후가 구분되는 공개 커밋을 선정했다. 각 프로그램에 같은 목표, 화면 크기, 시작 URL만 제공한다. 목표에는 기대 동작이 포함되며, 모델이 처음 보는 앱에서 버그의 존재 자체를 자유롭게 추측하는 평가는 아니다.

- [기준 재현](../evaluation/functional_reference.mjs)으로 양쪽 버전에서 동일한 동작을 수행한다. 목표와 독립된 판정 코드, 조작 경로, 기대 결과를 검사기에서 분리한다. 한 폼은 모델 측정 전에 6단계 한도에 맞게 업종 목록에서 Gyms를 선택했다. 기존 동의 누락 결함과 판정이 동일함을 확인했다.
- [측정기](../evaluation/functional_benchmark.py)는 이전 검사기와 새 검사기의 코드 및 입력을 해시로 고정한다. 기준 경로와 다르면 탐지 성공에서 제외한다. 이전 방식은 역할과 이름 및 순번, 키로 대조한다. 새 방식은 실제 DOM 위치, 입력값, 선택값, 키와 대기 시간으로 대조한다.
- 자동 재현은 경고로 생성한 모든 테스트를 분모로 사용한다. 최초에 기준 경로에서 결함을 탐지하고 재실행에서 수정 전 실패와 수정 후 통과를 확인해야 성공이다. 임의의 단일 개발 서버를 검사하는 경우에는 정상 대조군이 없어 이 지표를 제공하지 않는다.
- [검증기](../evaluation/verify_functional.py)는 저장한 코드와 원본, 측정 순서, 화면 파일, 목표 경로, 재생 테스트, 통계와 MLflow를 다시 대조한다. 검증기는 생성한 코드를 실행하지 않는다. 완료한 실행은 덮어쓰지 않는다.

저장된 결과를 검사하고 보고서를 다시 만드는 방법은 아래와 같다. 마지막 두 명령에는 4807 포트의 로컬 MLflow가 필요하다.

```sh
python3 -BS evaluation/verify_functional.py --dev
python3 -BS evaluation/verify_functional.py
python3 -BS -m evaluation.functional_report
```

검사 결과는 `.local/journeys`에 남는다. 로컬 MLflow에는 측정 조건, 요약, 사례별 결과와 해시를 기록한다. 스크린샷과 실행 가능한 테스트는 MLflow로 복사하지 않는다. 보고서는 `artifacts/functional/report.html`에 저장한다.
