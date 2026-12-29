# 경로 자동 발견과 Playwright 회귀 테스트

어느 버튼을 누르는지 일일이 적지 않아도 된다. 예를 들어 모바일 사이트에서 **메뉴가 Escape 키로 닫혀야 합니다**라고 입력하면 모델이 메뉴를 여는 요소를 찾는다. Playwright는 실제로 메뉴를 열고 Escape 입력 뒤의 상태를 확인한다.

## 내 앱에서 실행하기

1. [Chromium과 로컬 Qwen 4B](ui-qa.md#fold에서-비교-다시-하기)를 준비한다. 앱 개발 서버와 Framepick의 `./start.sh`를 각각 실행한다.
2. [AI 연속 탐색](http://127.0.0.1:4699/journeys.html)에서 **새 탐색 → 경로 자동 발견**을 선택한다. 개인정보가 없는 테스트용 HTTP 주소와 포트를 입력하고 화면 크기를 선택한다.
3. 기대 동작을 한 가지 적는다. 메뉴 닫기, 상위 메뉴 유지, 대화상자에서 키보드 이동, 포커스 복귀 등을 확인할 수 있다. **비워 두면** 열 수 있는 대화상자 하나를 찾아 Escape로 닫히는지 확인한다. 모든 페이지를 검사하는 모드는 지원하지 않는다.
4. 기본으로 켜진 [검사 목적 검증](route-review.md)이 실제 조작과 요청을 대조한다. [경로 재탐색과 화면 대조](recovery.md)가 켜져 있으면 다른 후보를 한 번 더 찾는다. 검증을 마친 뒤에도 경로가 다르거나 근거가 부족하면 판정과 테스트 생성을 보류한다. 단계별 화면과 포커스를 보고 목표로 한 창을 확인한다. 같은 동작이 반복되거나 막히면 최대 두 번 앞 단계로 돌아간다. 한 경로는 최대 6개 동작이다. 엉뚱한 창을 열었다면 [순서 지정](journeys.md)으로 동작을 명시할 수 있다.
5. 경고가 나온 경우 **테스트 다운로드**를 누른다. 로컬 수정 버전에서도 실행해 확인한다. 아래에서 URL과 파일 이름을 바꿔 사용한다.

```sh
# Framepick 저장소 루트에서 실행
FRAMEPICK_QA_URL=http://127.0.0.1:3000/ node --test ~/Downloads/001-regression.mjs
```

다운로드 파일은 Node 테스트 러너에서 Framepick의 [Playwright 실행 코드](../audit/discovery.mjs)를 불러온다. 화면 대조를 사용한 테스트는 [화면 대조 실행 코드](../audit/recovery.mjs)도 불러온다. Playwright와 Chromium을 설치한 Framepick 저장소가 필요하다. 재생 시 Qwen은 사용하지 않는다. 동작, 뷰포트와 판정 조건이 데이터로 포함된다. 요소 이름에 민감한 내용이 있을 수 있으므로 파일을 공유하기 전에 확인한다.

- **같은 버전에서 재현**은 새 브라우저에서도 같은 검증문이 실패했다는 의미다. 잘못된 경로도 반복해서 실패할 수 있다.
- **수정 전후 재현 확인**은 기준 경로와 알려진 결함이 일치하고 같은 파일이 수정 전 실패, 수정 후 통과한 벤치마크 사례에만 표시한다. 테스트를 실행하지 못한 경우에는 **실행 오류**로 구분한다.
- **미도달**은 기준 순서와 다르거나 목표를 찾지 못한 경우다. **미판정**은 근거가 부족한 경우다. 둘 다 정상 판정에서 제외한다. 내 앱에는 별도 정답이 없으므로 실제 경로와 기대 결과를 확인한다.

## 탐색과 검증 방식

Qwen은 목표, 이전 동작, 현재 DOM에서 읽은 역할과 이름, 영역, 포커스, 새로 나타난 요소를 보고 후보를 고른다. 키보드와 메뉴 동작에는 명시적 규칙도 사용한다. 사용자가 기록한 클릭 순서나 정답 화면을 요구하지 않는다. 캡처는 사용자가 확인할 수 있도록 남긴다. 브라우저에서 다시 읽은 펼침 상태, 메뉴 계층, 포커스 등을 비교해 판정한다. 중첩된 창이나 늦게 갱신되는 화면, 비슷한 이름의 버튼에서는 잘못된 경고가 날 수 있다.

[접근 제한 및 저장 범위](journeys.md#저장-및-접근-범위)는 순서 지정과 같다. 사용자 검사와 생성한 테스트는 로컬에 저장한다. 벤치마크만 로컬 MLflow 실험 `Framepick - UI discovery`에 기록한다. 실험에는 실행 파일이나 캡처 원본을 넣지 않는다.

## 측정 재현

프로젝트별 수정 커밋과 제약은 [UXID Lab](../evaluation/discovery_cases/a/README.md), [W3C와 Accessible Modal Window 공식 예제](../evaluation/discovery_cases/b/README.md), [VTC Visualizer와 Maio OS](../evaluation/discovery_cases/c/README.md), [55 Malin Road](../evaluation/discovery_cases/d/README.md), [FocusDrop](../evaluation/discovery_cases/e/README.md)에 기록했다. 준비 단계에서만 원본을 받아 해시를 확인한다. 원격 운영 사이트에 테스트를 실행하지 않는다.

```sh
for group in a b c d e; do
  python3 evaluation/discovery_cases/"$group"/demo.py prepare || break
  python3 evaluation/discovery_cases/"$group"/demo.py check || break
done
```

각 그룹의 `python3 evaluation/discovery_cases/a/demo.py serve`를 별도 터미널에서 실행한다. 경로의 `a`를 해당 그룹으로 바꾼다. `./start-mlflow.sh`를 실행하고 다음 명령을 저장소 루트에서 실행한다.

```sh
export PYTHONPATH=. MLFLOW_DISABLE_TELEMETRY=true
# a, b, c 그룹
node evaluation/discovery_reference.mjs
.venv/bin/python -m evaluation.discovery_benchmark
python3 -BS evaluation/verify_discovery.py
# 별도 검증에 사용한 d, e 그룹
node evaluation/discovery_reference.mjs --holdout
.venv/bin/python -m evaluation.discovery_benchmark --holdout
python3 -BS evaluation/verify_discovery.py "$(cat artifacts/discovery/id-holdout)"
```

기존 연속 탐색과 경로 자동 발견에 같은 목표 문장만 제공한다. 정답과 기준 경로는 원본 사이트에서 따로 확인한다. 두 방식에 선택자, 조작 순서, 정답을 제공하지 않는다. 모델의 사전 학습에 포함됐는지는 확인할 수 없다.

- 탐지율은 기준 경로를 따라가서 경고한 결함 수를 전체 결함 수로 나눈다. 미도달 결함도 분모에 남긴다.
- 오탐률은 정상 사례에서 경고한 수를 전체 정상 수로 나눈다. 경로를 잘못 따라가 발생한 경고도 포함한다. 미도달은 별도로 표시한다.
- 검증 시간은 모델 준비와 각 사례의 브라우저 실행, 추론, 조작, 캡처, 판정까지 합산한다. 테스트 생성과 두 버전 재생은 별도로 합산한다. 사이트 준비와 정답 수집, MLflow 기록은 제외한다.
- 현재 코드를 다시 실행하면 현재 버전의 결과가 나온다. 동일한 기준 사례의 이전 측정이 있으면 `--reuse 실행ID`로 기존 방식의 관찰값을 재사용할 수 있다. 같은 과제에서 조정한 결과와 새 프로젝트에서 처음 측정한 결과를 구분한다.
