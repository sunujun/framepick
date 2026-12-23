# 실험 코드 확인하기

[기본 설치](../README.md#빠른-시작)를 마치면 선택지와 영역을 어떻게 분석하는지 아래 예제로 확인할 수 있습니다. 실제 웹사이트나 사용자 계정, 학습한 가중치가 필요 없습니다. [평가 결과만 다시 계산](../evaluation/README.md)하려면 Python 표준 라이브러리만 있으면 됩니다.

## iframe 안의 선택지 세 개 찾기

저장소 루트에서 `./setup-web.sh`를 한 번 실행한 뒤 아래 코드를 터미널에 붙여 넣습니다. Playwright가 네트워크 연결을 끈 브라우저에 작은 설문 문항을 만듭니다.

```sh
node --input-type=module <<'JS'
import { chromium } from 'playwright';
import { fieldGroups } from './audit/field-groups.mjs';
import { regions } from './audit/regions.mjs';

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ offline: true });
  await page.setContent(`<iframe srcdoc='<main>
    <input type=radio name=length><input type=radio name=length>
    <input type=radio name=length>
  </main>'></iframe>`);
  const fields = await page.evaluate(fieldGroups);
  console.log('외부 문서', fields.items.length);
  await regions(page, fields);
  console.log('내부 입력 포함', fields.items.length, fields.items.map(i => i.choiceGroup));
} finally {
  await browser.close();
}
JS
```

바깥 문서에서는 0개, 내부 입력을 합치면 3개가 나옵니다. 묶음 번호는 `[1, 1, 1]`입니다. 마지막 입력의 이름을 바꾸면 세 항목이 더 이상 같은 묶음에 속하지 않습니다. [테스트](../tests/site-frame-fields.mjs)에서는 중첩된 문서, 스크롤, 가려진 입력, CSS 배율, 전체 96개 제한도 확인합니다.

## 가까운 결과와 실제로 바뀐 결과 구별하기

여기서는 위 예제와 같은 구조의 선택지 세 개 아래에 결과 카드 한 장을 배치합니다. 입력의 좌표는 화면을 1,000으로 나눈 단위, 카드의 좌표는 0~1 사이의 비율입니다. 두 좌표 모두 왼쪽, 위쪽, 너비, 높이 순서입니다.

```sh
.venv/bin/python - <<'PY'
from site_relations import features

fields = [
    {"kind": "toggle", "choiceGroup": 1, "box": [x, 100, 20, 20]}
    for x in (100, 140, 180)
]
results = [{"role": "card", "box": [0.10, 0.25, 0.4, 0.1]}]
_, info = features({"fieldGroups": {"items": fields}, "objects": {"items": results}})
print(info)
PY
```

`adjustableControls`와 `nearResults`는 각각 1입니다. 독립적으로 바꿀 수 있는 조건 한 개가 카드 근처에 있습니다. 아무것도 누르지 않아 `responseEvents`와 `resultChanges`는 모두 0입니다. [모델 입력을 만드는 코드](../site_relations.py)에서 이 네 값을 따로 계산합니다.

## 학습 코드의 입력과 출력

아래부터는 **별도 학습 자료가 있는 환경**을 위한 설명입니다. 위의 두 예제나 공개 평가 CSV만으로는 당시 모델을 다시 학습할 수 없습니다. 개인 라이브러리, 수집한 웹 화면, 원본 DOM, 이미지 벡터, 학습 인덱스와 모델 파일은 저장소에 넣지 않았습니다.

두 학습 스크립트는 모두 기존 v6.2 파일을 입력으로 받습니다. 각 버전은 별도 출력 폴더에 저장합니다. `ready.npz`는 분류기, `ready.sha256`은 파일 확인용 값, `oof.npz`는 각 검증 그룹의 예측, `model.json`은 학습 요약입니다. 이 파일을 만들면 기존 앱의 기본 모델이 자동으로 바뀌지는 않습니다.

| 버전 | 학습 코드와 옵션 | 판단에 사용한 정보 |
|---|---|---|
| v7 | [train_choices.py](../train_choices.py) | 314개 도메인에서 묶음이 있는 경우와 없는 경우를 나눠 설정 후보를 보정 |
| v7.1 | 같은 스크립트에 `--calibrate-groups` | 검증 그룹에서 얻은 예측으로 기존 설정 후보를 제외하는 기준 조정 |
| v8 | [train_joint.py](../train_joint.py) | 817개 도메인의 이미지·문구·영역 관계·선택지 구조로 대표 유형과 조작 목적, 설정 여부를 각각 학습 |
| v8.1 | 같은 스크립트에 `--keep-review` | v8의 계수를 유지하고 첫 판단이 불확실할 때 기존 Qwen 재검토를 보존 |

### v7 계열

학습용 scikit-learn 버전은 [requirements-training.txt](../requirements-training.txt)에 고정했습니다. `manifest`는 한 화면에 한 행인 JSON 배열입니다. `path`는 `evidence.fieldGroups`가 있는 JSON 파일, `domain`과 `sha`는 중복 확인용 값입니다. `fold`는 0~4 사이의 검증 그룹입니다. `label`은 부가 설정 유무, `prior`는 기존 점수, `observed`는 조건 변화 관찰 여부, `groups`와 `options`는 묶음과 선택지 수입니다.

```sh
.venv/bin/python -m pip install -r requirements-training.txt
.venv/bin/python train_choices.py --help
# 입력 순서: manifest prior_model dest [--calibrate-groups]
```

### v8 계열

학습 배열에는 `path`, `domain`, `sha` 외에 `primary`(대표 유형), `role`(조작 목적), `setting`(부가 설정 유무), `old`(기존 대표 유형), `prior`(기존 설정 점수)가 필요합니다. 미판독 값은 `null`로 구별합니다. 각 JSON 옆에는 같은 파일명의 PNG가 있어야 합니다. `vectors`는 같은 행 순서로 저장한 768차원 SigLIP 벡터의 NumPy 배열입니다.

[인코더](../site_joint.py)는 이미지 768개, 단어의 해시 빈도 1,536개, 영역 관계 144개, 선택지와 입력 구조 89개에 상수항을 더합니다. 대표 유형, 조작 목적, 설정 여부마다 다섯 그룹으로 교차 검증해 각 특징의 비중과 정규화 강도를 고릅니다. 이 단계에서 얻은 점수는 학습 조건을 고르는 데 썼습니다. 신규 화면 평가와는 구분합니다.

```sh
.venv/bin/python train_joint.py --help
# 입력 순서: manifest vectors base dest [--keep-review]
```

공개 전 같은 로컬 입력으로 네 가지 옵션을 다시 실행했습니다. 각 `ready.npz`가 당시 사용한 파일과 바이트 단위로 일치하는 것을 확인했습니다. [테스트용 데이터로 학습을 확인하는 코드](../tests/test_experiment_training.py)는 v8과 v8.1의 계수가 같고 재검토 설정만 달라지는지 확인합니다.

### 앱에서 실험 모델을 선택하는 조건

[모델 로더](../site_interactions.py)는 `artifacts/learning/interaction-web-v8.1.npz`와 같은 이름의 `.sha256`, 학습에 사용한 상위 객체 모델과의 호환성을 확인합니다. [웹 검사](../site_review.py)는 화면 인덱스와 SigLIP, 의미 비교, 모달, 영역, 작업 목적, UI 객체 모델 등 선행 자료가 준비돼야 상호작용 옵션을 켭니다. Qwen 설치만 마친 상태에서는 이 옵션이 표시되지 않습니다.

필요한 모델이 모두 있는 경우 `FRAMEPICK_INTERACTIONS_MODEL=v8.1 ./start.sh`로 실행합니다. 환경 변수는 `v6.2`, `v7`, `v7.1`, `v8`, `v8.1` 중 하나입니다. 생략하면 v6.2를 사용합니다. 웹 검사에서는 **상호작용·부가 유형 재학습 (실험)**, CLI에서는 `--interactions`를 사용합니다. v8 계열은 조건에 따라 대표 유형을 조정합니다. 여기서 나온 부가 설정 후보는 자동으로 확정하지 않습니다.

[개선 기록](decisions.md) · [검증 결과와 익명 자료](../evaluation/README.md) · [프로젝트 소개](../README.md)
