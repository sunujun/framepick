# Framepick

**앱·웹 스크린샷을 모아 로컬 AI로 화면 구성을 분석하고, 직접 구현한 웹 페이지의 수정 전후를 비교하는 Mac용 도구입니다.**

상품 필터를 만들려고 예전에 저장한 스크린샷을 찾다 보면, 파일 이름보다 화면에 적힌 단어가 먼저 떠오릅니다. 그 단어로 화면을 찾아 버튼 배치를 살펴보고, 구현한 뒤에는 모바일에서도 버튼이 다 보이는지 확인하고 싶었습니다. 이 두 작업을 한곳에서 하려고 Framepick을 만들었습니다.

[빠른 시작](#빠른-시작) · [모바일 예제](#모바일에서-필터가-잘리는-문제-재현하기) · [AI 개선 기록](docs/decisions.md) · [평가 자료](evaluation/README.md) · [포트폴리오](https://sunujun-portfolio.vercel.app/#project-framepick)

![Framepick에서 Ambient를 검색하고 문자 영역과 로컬 AI의 분류 근거를 확인한 뒤 모바일 웹 검사 기록을 비교하는 시연](docs/walkthrough.gif)

*약 19초 시연입니다. 직접 실행해 저장한 AI 분석과 웹 검사 결과를 다시 열었습니다. 아래에서 각 장면을 정지 화면으로 볼 수 있습니다.*

## 음반 쇼핑몰의 필터를 만든다면

### 1. 화면에 적힌 단어로 레퍼런스 찾기

라이브러리에 저장한 여덟 장 중 음반 목록을 찾습니다. 제목은 ‘음반 검색 결과’지만 검색창에 `Ambient`를 입력해도 찾을 수 있습니다. Framepick이 스크린샷에서 읽어 둔 문구입니다. 참고할 화면은 **분류 · 보드**에서 ‘검색과 필터’처럼 작업별로 묶어 둡니다.

<details>
<summary>라이브러리 화면 보기</summary>

![테스트용 화면 여덟 장을 등록하고 검색과 필터, 콘텐츠 탐색, 편집 도구 보드로 정리한 라이브러리](docs/library.png)

</details>

### 2. 필터와 정렬 버튼의 배치 살펴보기

**빠른 분석**에서 인식한 문자 영역과 주요 색상을 확인합니다. **AI 분석**을 열면 로컬에서 실행한 Qwen이 이 화면을 왜 목록으로 분류했는지 보여 줍니다. 이 예제에서는 상단의 필터와 정렬 옵션을 근거로 들었습니다.

![원본 음반 목록 옆에 Qwen이 추정한 화면 유형, 분류 근거, 예상 사용 흐름을 표시한 모습](docs/analysis.png)

AI가 제시한 사용 흐름은 이미지에서 추정한 가설입니다. 실제로 키보드로 버튼에 접근할 수 있는지, 화면 밖으로 밀리는 요소가 있는지는 **웹 검사**에서 브라우저로 확인합니다.

### 3. 구현한 웹 페이지에서 문제를 찾고 수정 전후 비교하기

같은 음반 목록을 모바일용으로 구현한 [정적 예제](docs/demo/index.html)를 검사했습니다. 너비 390px에서 마지막 정렬 버튼이 화면 밖으로 밀렸습니다. 필터를 한 줄로 고정한 CSS를 바꿔 버튼이 다음 줄로 내려가게 했습니다.

| 같은 주소에서 측정한 항목 | 수정 전 | 수정 후 |
|---|---:|---:|
| 가로 넘침 | 103px | **0px** |
| 검토 항목 | 2건 | 1건 |

남은 한 건은 Lighthouse가 찾은 페이지 설명(`meta description`) 누락입니다. 줄바꿈과 관계없는 항목이라 그대로 남았습니다.

![모바일 웹 검사에서 가로 스크롤을 발견하고 원인 후보로 다섯 번째 버튼의 CSS 선택자를 표시한 화면](docs/mobile.png)

<details>
<summary>두 검사 기록의 지표 비교표 보기</summary>

![수정 전후 두 번의 모바일 검사에서 가로 넘침이 103px에서 0px로 줄어든 비교표](docs/compare.png)

</details>

## 빠른 시작

Apple Silicon Mac과 Python 3.13에서 확인했습니다. Python 3.12 이상이 필요합니다. 스크린샷의 문자를 읽으려면 macOS Vision과 Swift 컴파일러가 필요합니다. `swiftc --version`으로 확인하고, 개발 도구가 없다면 `xcode-select --install`로 설치하세요. 한국어 OCR은 macOS 13 이상에서 지원합니다.

```sh
git clone https://github.com/sunujun/framepick.git
cd framepick
./setup.sh
./start.sh
```

터미널을 켜 둔 채 [Framepick 열기](http://127.0.0.1:4699/)를 누릅니다. 종료할 때는 터미널에서 `Ctrl+C`를 누릅니다. 다음 실행부터는 `./start.sh`만 필요합니다.

1. **화면 추가**에서 [docs/demo/records.png](docs/demo/records.png)를 선택합니다.
2. 분석 창이 열리면 **Esc**로 닫습니다. 라이브러리에서 **⌘K**를 누르고 `Ambient`를 검색합니다.
3. 카드를 열고 **문자 영역**을 눌러 검색에 사용한 글자가 어디에 있는지 확인합니다. **Esc**로 돌아옵니다.

여기까지는 Node.js나 Qwen이 필요 없습니다. 필요한 기능만 아래에서 추가하세요.

### 모바일에서 필터가 잘리는 문제 재현하기

웹 검사에는 Node.js 22.13 이상과 npm이 필요합니다. Framepick을 종료하고 프로젝트 폴더에서 실행합니다.

```sh
./setup-web.sh
./start.sh
```

두 번째 터미널에서 같은 프로젝트 폴더로 이동한 뒤 예제 폴더만 로컬로 엽니다.

```sh
python3 -m http.server 4178 --bind 127.0.0.1 --directory docs/demo
```

1. **웹 검사**에 `http://127.0.0.1:4178/`을 입력합니다. **모바일**과 **로컬 주소 허용**을 선택합니다.
2. **AI 유형 추정**이 꺼져 있는지 확인하고 **Lighthouse 포함**을 켭니다. **화면에 있어야 할 문구**에 `Ambient`를 넣고 **검사 시작**을 누릅니다.
3. **검토 항목**에서 가로 스크롤이 발생한 요소를 확인합니다. [예제 파일](docs/demo/index.html)의 `.filters`에서 `flex-wrap: nowrap;`을 `flex-wrap: wrap;`으로 바꾸고 저장합니다.
4. **다시 검사**를 누릅니다. 검사가 끝나면 **비교**를 눌러 두 기록의 **가로 넘침(px)** 값을 확인합니다. 환경에 따라 처음 넘친 너비와 Lighthouse 측정값은 달라질 수 있습니다.
5. 실습 후 예제 서버는 두 번째 터미널에서 `Ctrl+C`로 종료합니다. 예제의 필터 버튼은 배치와 키보드 이동을 확인하기 위한 것으로 상품을 걸러내지는 않습니다.

<details>
<summary>터미널에서 웹 검사 실행하기</summary>

Framepick과 예제 서버가 실행 중일 때 프로젝트 폴더에서 사용할 수 있습니다. `--quick`은 Lighthouse를, `--no-ai`는 AI 유형 추정을 생략합니다.

```sh
./framepick check http://127.0.0.1:4178/ --allow-local --mobile --quick --no-ai --expect Ambient
./framepick check http://127.0.0.1:4178/ --allow-local --mobile --no-ai --json > check.json
./framepick check --help
```

다른 예제 화면도 써 보려면 `node tests/fresh/desktop/render.cjs`를 실행합니다. Playwright가 `tests/fresh/desktop/`에 PNG 12장을 만듭니다. 이 중 `04.png`가 위의 음반 검색 화면입니다.

</details>

### 로컬 AI로 스크린샷 검토하기

Apple Silicon Mac에서 Framepick을 종료한 뒤 실행합니다. 처음에는 llama.cpp와 Qwen3-VL 4B 모델 등 약 3.4GB를 내려받습니다.

```sh
./setup-ai.sh
./start.sh
```

라이브러리에서 이미지를 열고 **AI 분석 → 화면 구성 → 분석 시작**을 누릅니다. 사용 흐름을 중심으로 검토할 수도 있습니다. **자동 재검토**를 선택하면 판단이 불확실한 경우 원본을 다시 보고 근거가 부족한 제안을 수정하거나 보류합니다.

모델은 각자의 Mac에서 실행됩니다. 유료 API 키나 개발자의 계정은 필요 없습니다. 설치 파일을 받거나 외부 웹사이트를 검사할 때는 네트워크를 사용합니다.

## 내부 구조

브라우저에서 연 Framepick이 [로컬 FastAPI 서버](server.py)와 통신합니다. 서버는 스크린샷과 웹 주소를 서로 다른 방식으로 분석하고 검사 기록을 SQLite에 저장합니다. **웹 검사 → 라이브러리에 추가 · AI 분석**으로 직접 구현한 화면도 레퍼런스와 함께 관리할 수 있습니다.

| 입력 | 처리 과정 | 결과 |
|---|---|---|
| 앱·웹 스크린샷 | [macOS Vision](vision.swift)과 [이미지 처리](vision.py) | 문구 검색, 색상 추출, 유사 화면 비교 |
| 검토할 이미지 | [Qwen3-VL](vl_engine.py) → [재검토 대상 선택](adaptive_review.py) → [제안 검증](verify_pass.py) | 분류 근거, 예상 사용 흐름, 개선 제안과 정적 HTML 시안 |
| 웹 주소 | [Playwright와 Lighthouse](audit/run.mjs) → [검사 기록](site_review.py) | DOM, 키보드 이동, 브라우저 오류, 성능 지표 비교 |
| 직접 검토한 분류 | [학습](site_training.py) → [교차 검증](site_validation.py) → [실험 기록](site_experiments.py) | 실험용 분류기의 성능 비교와 채택 여부 결정 |

## 계산기 입력란을 왜 설정으로 분류했을까

필터가 있는 화면을 찾는데 대출 계산기가 섞여 나왔습니다. 둘 다 숫자를 입력할 수 있지만, 한쪽에서는 검색 범위를 좁히고 다른 쪽에서는 상환액을 계산합니다. 이 차이를 구분하기 위해 입력란 주변의 문구와 선택지가 속한 영역, 조작 뒤에 달라진 요소를 함께 살폈습니다.

웹사이트 50곳에서 v5와 v6.2를 다시 비교했을 때 **설정 후보 오탐은 8건에서 4건으로 줄었고 누락은 4건으로 같았습니다.** 놓치는 사례가 남아 있어 이 모델은 사람이 검토할 후보를 제안하는 데 사용했습니다. 학습과 설계에 쓰지 않은 별도 32장에서는 v6와 v6.2를 비교했습니다. 오탐이 7건에서 3건으로 줄었고 누락은 두 버전 모두 1건이었습니다.

[모델을 바꾼 과정과 채택 기준](docs/decisions.md) · [표본별 정밀도와 측정 조건](evaluation/README.md)

```sh
python3 evaluation/recalculate.py
```

Python 표준 라이브러리만으로 공개한 세 표본의 저장된 판정을 다시 집계합니다. 원본 웹 화면과 학습 인덱스, 실험용 분류기 가중치는 공개하지 않아 당시 추론을 그대로 재실행할 수는 없습니다. SigLIP과 Optuna, MLflow를 이용한 실험 코드 중 별도 학습 자료가 필요한 기능은 새 설치에서 비활성화됩니다.

단어 검색 화면에서는 단어 길이를 고르는 세 가지 선택지를 서로 다른 조작 세 개로 세고 있었습니다. 평가 후 [선택지를 묶는 코드](audit/field-groups.mjs)를 추가해 ‘조건 한 개, 선택지 세 개’로 기록하도록 바꿨습니다. 이 정보를 활용했을 때 처음 보는 화면에서도 오탐이 줄어드는지 확인하는 것이 다음 과제입니다.

## 테스트

기본 설치와 웹 검사 설치를 마친 뒤 실행합니다. 마지막 명령은 임시 서버에서 페이지 캡처, 비교, JSON 저장, 가져오기를 확인합니다.

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q tests
python3 -m unittest discover -s evaluation
npm test
node tests/site-live.cjs
```

별도 모델이나 학습 자료가 없는 환경에서는 관련 테스트를 건너뜁니다.

## 저장과 공유

단일 사용자용 로컬 서버입니다. 기본 저장 위치는 `.local/library.sqlite3`이며 별도 로그인이나 저장 파일 암호화는 없습니다. 이미지, 인식한 문구, URL, 메모가 캡처나 내보낸 파일에 남을 수 있습니다. 민감한 내용이 없는 개발용 화면으로 검사하세요. 직접 시연은 테스트 계정과 테스트 데이터가 있는 환경에서만 진행하세요.

폰트와 아이콘에 관한 안내는 [Pretendard](web/OFL-Pretendard.txt), [IBM Plex Sans](web/OFL-ibm-plex-sans.txt), [Lucide](web/LICENSE-lucide.txt)에 있습니다.
