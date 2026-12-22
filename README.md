# Framepick

개발 중인 화면을 모아 두고 변경 전후를 비교하는 로컬 도구입니다. 스크린샷의 문구로 화면을 찾고, 같은 주소를 모바일과 데스크톱에서 열어 레이아웃과 키보드 이동, 브라우저 오류를 확인할 수 있습니다.

[개선 기록 읽기](docs/decisions.md) · [평가 수치 다시 계산하기](evaluation/README.md) · [포트폴리오에서 세 버전 비교하기](https://sunujun-portfolio.vercel.app/#project-framepick)

![Framepick 라이브러리에 저장한 테스트용 화면](docs/library.png)

*저장소의 테스트 코드로 만든 예시 화면 8장을 가져와 제목과 분류를 검토한 모습입니다.*

## 이 프로젝트에서 다룬 문제

대출 계산기에 금액을 넣으면 상환액이 달라집니다. 상품 목록에서 가격을 고르면 검색 결과가 달라집니다. 초기 모델은 두 입력을 모두 별도 설정으로 분류했습니다.

입력란의 모양만으로 둘을 구별하기 어려워 화면의 제목과 버튼, 주변 항목, 조작 뒤에 달라진 부분을 함께 확인했습니다. 같은 웹사이트 50곳을 다시 평가했을 때 설정 후보 오탐은 **8건에서 4건**으로 줄었습니다. 놓친 설정은 두 버전 모두 4건이었습니다. 이 결과를 바탕으로 새 모델은 검토할 후보만 제안하게 했습니다.

앱이나 모델을 설치하지 않아도 다음 명령으로 [공개한 세 표본](evaluation/)의 집계를 확인할 수 있습니다.

```sh
git clone https://github.com/sunujun/framepick.git
cd framepick
python3 evaluation/recalculate.py
```

## 내 Mac에서 시작하기

Apple Silicon Mac과 Python 3.13에서 확인했습니다. Python 3.12 이상이 필요합니다. 글자와 이미지 특징 추출에는 macOS Vision과 Swift를 사용합니다. 웹 검사에는 Node.js 22.13 이상과 npm이 필요합니다.

```sh
# 위에서 내려받은 framepick 폴더에서 실행합니다.
./setup.sh
./setup-web.sh
./start.sh
```

터미널을 켜 둔 채 [Framepick 열기](http://127.0.0.1:4699/)를 누르세요. 다음부터는 `./start.sh`만 실행합니다. 종료할 때는 서버 터미널에서 Ctrl+C를 누릅니다. 스크린샷만 정리한다면 `./setup-web.sh`를 건너뛰어도 됩니다.

### 1. 예시 화면으로 검색해 보기

두 번째 터미널에서 프로젝트 폴더로 이동한 뒤 다음 명령을 실행합니다.

```sh
node tests/fresh/desktop/render.cjs
```

1. 라이브러리에서 **화면 추가**를 눌러 `tests/fresh/desktop/`의 PNG 몇 장을 넣습니다.
2. ⌘K를 누르고 화면에 보이는 단어로 검색합니다. 카드를 열면 인식한 문자 영역과 색상을 확인할 수 있습니다.
3. **분류 · 보드**에서 유형과 태그를 수정합니다. 다시 분석해도 직접 검토한 값은 유지됩니다.

### 2. 개발 중인 페이지 비교하기

**웹 검사**에서 주소와 화면 크기를 선택합니다. 개발 서버를 쓸 때만 **로컬 주소 허용**을 켭니다. 첫 검사에서는 AI 유형 추정과 Lighthouse를 끄고 캡처를 확인하세요. 코드를 수정한 뒤 **다시 검사 → 비교**를 누르면 두 실행의 차이를 볼 수 있습니다.

아래는 3000번 포트에서 실행 중인 개발 서버를 검사하는 예시입니다. 주소는 사용하는 개발 서버에 맞게 바꿔 주세요.

```sh
./framepick check http://localhost:3000 --allow-local --mobile --quick --no-ai
./framepick check http://localhost:3000 --allow-local --no-ai --json > check.json
./framepick check --help
```

### 3. 선택 사항으로 로컬 Qwen 사용하기

```sh
# 앱을 종료한 다음 실행합니다.
./setup-ai.sh
./start.sh
```

Apple Silicon용 llama.cpp와 Qwen3-VL 4B 모델을 내려받습니다. 첫 다운로드에는 약 3.4GB가 필요합니다. 가중치는 각자 사용하는 Mac에 저장됩니다. 로컬 추론에 유료 API 키나 개발자의 계정은 필요하지 않습니다. 설치 파일을 받을 때와 웹사이트를 검사할 때는 네트워크를 사용합니다.

| 범위 | 사용 가능한 기능 |
|---|---|
| 기본 설치 | 스크린샷 관리, OCR 검색, 태그와 보드, 색상과 정적 HTML 시안 |
| 웹 검사 설치 | Playwright 캡처, DOM 및 키보드 이동 검사, Lighthouse, 실행 결과 비교 |
| Qwen 설치 | 캡처에 대한 로컬 AI 검토와 웹 화면 유형 추정 |
| 이 저장소의 실험 코드 | SigLIP 특징, 사용자 수정값 학습, Optuna 최적화, MLflow 기록, 작업 목적과 부가 유형 분류 |

마지막 행의 기능 중 학습 인덱스나 별도 가중치가 필요한 기능은 새 설치에서 비활성화됩니다. 개인 라이브러리, 수집한 외부 웹 화면, 학습 인덱스와 v6.2 가중치는 배포하지 않습니다. `setup-siglip.sh`는 인코더를 준비합니다. 실험 당시의 분류기를 설치하려면 별도의 학습 자료가 필요합니다. [평가 도구](evaluation/)는 저장된 판정으로 통계를 다시 계산하며 추론을 다시 실행하지 않습니다.

## 구현 살펴보기

| 궁금한 점 | 코드 |
|---|---|
| 화면을 저장하고 검색하는 과정 | [FastAPI와 SQLite](server.py) · [이미지 처리](vision.py) · [macOS Vision](vision.swift) |
| 브라우저에서 확인하는 정보 | [웹 검사](audit/run.mjs) · [입력 항목 묶음](audit/field-groups.mjs) · [조작 전후 변화](audit/purpose.mjs) |
| AI 결과를 검토하는 과정 | [Qwen 실행](vl_engine.py) · [검토 대상 선택](adaptive_review.py) · [제안 검증](verify_pass.py) |
| 설정 후보를 고르는 기준 | [작업 목적](site_purpose.py) · [계산과 검색](site_operation.py) · [최종 후보](site_interactions.py) |
| 재학습과 모델 채택 | [학습](site_training.py) · [교차 검증](site_validation.py) · [실험 기록](site_experiments.py) |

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
