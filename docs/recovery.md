# 검사 목적이 다를 때 경로 다시 찾기

[AI 연속 탐색](http://127.0.0.1:4699/journeys.html)에서 **새 탐색 → 경로 자동 발견**을 선택한다. **탐색 결과를 검사 목적과 따로 대조**와 **경로 재탐색과 화면 대조**가 기본으로 켜져 있다. 두 번째 옵션만 끄면 이전 버전처럼 한 경로를 목적과 대조하고 멈춘다. 이 설정은 순서 지정 검사에는 적용되지 않는다.

개발 서버 주소와 기대 결과를 입력한다. 한 번에 동작 하나를 확인하는 편이 좋다.

- 모바일 메뉴가 Escape 키로 닫히고 메뉴를 연 버튼으로 포커스가 돌아와야 합니다.
- 키보드만 사용해서 페이지 처음부터 문의 링크까지 이동할 수 있어야 합니다.
- 사진을 확대했을 때 닫기 버튼에서 Tab을 누르면 첫 항목으로 포커스가 이동해야 합니다.

개인정보가 없는 로컬 앱으로 검사한다. 클릭과 키 입력은 상태를 바꿀 수 있다. 외부 페이지와 임의의 스크립트, 폼 전송, Enter는 허용하지 않는다. 준비와 접근 범위는 [자동 탐색 안내](discovery.md)를 참고한다.

## 결과 읽기

**재시도**를 열면 처음 고른 동작과 제외한 이유가 보인다. 예를 들어 잘못된 카드를 열었다면 같은 위치에서 해당 동작을 제외하고 새 브라우저 환경에서 한 번 더 찾는다. 조작 방식이 다르면 사용자가 요구한 방법을 다시 확인한다. 화면 자체가 정상인지, 오류가 났는지는 재시도 기준으로 쓰지 않는다. 같은 경로가 반복되거나 다른 후보가 없으면 보류될 수 있다.

**키보드 모드**는 현재 화면의 포커스 후보를 읽고 Tab 또는 Shift+Tab을 직접 보낸다. 도중에 클릭하거나 강제로 포커스를 지정하지 않는다. 검사 목적이 버튼으로 창을 연 뒤 키를 누르는 것이라면 해당 버튼을 클릭해 시작 상태를 만들 수 있다. 키를 누르기 직전의 포커스와 영역도 기록한다. 키보드로 링크에 도달하는 검사와 링크를 따라가는 검사를 따로 판단한다.

**화면 대조**는 검사 종류에 따라 근거가 다르다.

- 메뉴나 창을 닫을 때는 열기 전, 마지막 조작 직전, 조작 후의 캡처를 비교한다. 새로 나타난 요소 범위에서 밝기가 달라진 지점을 골라 열린 상태와 초기 상태 중 어느 쪽에 더 가까운지 확인한다. 이 비율은 분류 정확도나 모델의 확신도가 아니다. 화면과 조작 가능한 요소의 잔류 여부가 충돌하면 결론을 보류한다.
- 포커스 검사에서는 실제 활성 요소, 화면에 가려졌는지, 이동한 영역과 탭 순서를 본다. 포커스가 지정된 요소에 도달한 것만으로 포커스 테두리가 잘 보이는지 알 수는 없다.
- 일부 검사에는 비교할 이미지나 영역이 부족하다. 이때 기존 브라우저 판정만 남을 수 있다. 검증 근거와 목적 일치 여부, 최종 결함 판정을 따로 읽는다.

Qwen3-VL 4B가 로컬에서 목표와 브라우저의 요소 정보를 보고 후보를 고르고, 별도 요청으로 조작 내역을 검토한다. 입력 횟수처럼 브라우저 기록으로 확인할 수 있는 조건은 코드에서 직접 검사한다. 첫 포커스에 본문 바로가기가 필요한 경우에는 모델을 부르지 않고 실제 링크의 가시성과 목적지 영역을 검사한다. 검토 요청에는 마지막 화면, 결함 판정, 평가용 정답을 넣지 않는다. 픽셀 대조와 키보드 입력은 Playwright 실행 코드가 담당한다. 한 경로는 최대 6단계다. 이름이 같은 링크, 주소 이동, 늦게 움직이는 패널, 여러 동작을 한 문장으로 요청하는 경우는 사람이 확인해야 한다.

실제 결함으로 의심되면 단계별 화면에서 **어떤 요소를 조작했는지** 먼저 확인한다. [회귀 테스트 다운로드](discovery.md) 후 같은 저장소 루트에서 실행한다. 새 테스트는 `audit/recovery.mjs`를 사용하며 모델을 다시 부르지 않는다. 내 앱에서 한 번 더 실패한 것과 수정 후 통과까지 검증한 경우는 구분한다.

## 비교 실험 실행

동일한 Qwen 가중치와 서로 독립적인 새 브라우저를 사용한다. 비교 대상은 [기존 목적 검증](route-review.md)과 재탐색을 포함한 새 방식이다. 새로 실행할 때는 서버 준비 후 아래 명령을 쓴다. 원본을 받을 때만 GitHub 연결이 필요하다.

- 첫 비교는 [모바일 메뉴](../evaluation/discovery_cases/n/README.md), [키보드 이동](../evaluation/discovery_cases/o/README.md), [명령 창과 문서 탐색](../evaluation/discovery_cases/p/README.md)에서 실행한다.
- 추가 비교는 [Voces con Color](../evaluation/discovery_cases/q/README.md), [Hans Cho](../evaluation/discovery_cases/r/README.md), [Talon Construction](../evaluation/discovery_cases/s/README.md)에서 실행한다.
- 키보드 전용 비교는 [Halo Quotes](../evaluation/discovery_cases/t/README.md), [2DATO](../evaluation/discovery_cases/u/README.md)로 진행한다.

각 README의 준비와 해시 확인을 마치고 해당 묶음의 서버를 별도 터미널에서 실행한다. 로컬 MLflow는 `./start-mlflow.sh`로 실행한다.

```sh
export PYTHONPATH=. MLFLOW_DISABLE_TELEMETRY=true
node evaluation/discovery_reference.mjs --recovery
.venv/bin/python -m evaluation.recovery_benchmark
python3 -BS evaluation/verify_recovery.py

node evaluation/discovery_reference.mjs --recovery --groups=qrs
.venv/bin/python -m evaluation.recovery_benchmark --groups qrs
python3 -BS evaluation/verify_recovery.py "$(cat artifacts/recovery/id-qrs)"

node evaluation/discovery_reference.mjs --recovery --groups=tu
.venv/bin/python -m evaluation.recovery_benchmark --groups tu
python3 -BS evaluation/verify_recovery.py "$(cat artifacts/recovery/id-tu)"

```

각 실행의 코드 묶음과 기준 경로는 로컬에 해시로 고정한다. MLflow의 **Framepick - UI discovery**에는 두 방식의 지표와 입력 해시, 사례별 요약을 기록한다. 원본 캡처와 실제 테스트 파일은 Framepick의 로컬 검사 기록에만 보관한다.

**미판정률**에는 기준 경로와 다른 조작, 실행 오류, 목적 불일치, 판단 근거 부족을 포함한다. **결함 탐지율**의 분모에는 놓친 결함도, **오탐률**에는 정상 사례에서 경로가 다른데 발생한 경고도 포함한다. **회귀 테스트 재현 성공률**은 생성된 파일 중 기준 경로에서 알려진 문제를 재현하고 수정 전 실패와 수정 후 통과를 모두 확인한 비율이다. **검증 시간**은 모델 준비부터 탐색과 판정까지의 누적 시간이다. 테스트 생성과 양쪽 버전 재실행 시간은 별도로 합산한다. 기준 경로를 정하는 시간과 실험 저장 시간은 제외한다.

## 기존 결과 다시 보기

각 실험의 첫 측정 후 코드가 바뀌었다. 위 명령은 현재 코드로 새 측정을 시작한다. 실행 기록과 MLflow만 다시 대조할 때는 저장해 둔 실행 ID를 `python3 -BS evaluation/verify_recovery.py` 뒤에 인자로 넣는다. MLflow의 로컬 서버가 실행 중이어야 한다.

키보드 과제에서 발견한 문제를 수정한 뒤에는 `--groups tu --repeat`로 같은 대상을 다시 측정했다. `id-tu-repeat`에 별도 실행 ID가 기록된다. 네 번의 측정과 로컬 MLflow 기록이 모두 남아 있는 경우 `.venv/bin/python -m evaluation.recovery_report`로 `artifacts/recovery/report.html`을 생성할 수 있다.

메뉴의 닫힘과 키보드 순환, 포커스 이동은 지원하는 검사 범위가 서로 다르다. 기준 시나리오가 복합 조건을 포함하더라도 자동 검사가 모든 조건을 확인한다는 보장은 없다. 예를 들어 메뉴가 닫혔어도 요청한 콘텐츠가 보이는지 확인하려면 목적지의 제목과 본문까지 직접 살펴야 한다.
