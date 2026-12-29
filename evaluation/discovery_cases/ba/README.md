# 그룹 ba · 화면에서 확인할 수 있는 기능 결함 11건

각 저장소의 실제 수정 커밋과 그 직전 단일 부모를 별도 로컬 포트에서 실행한다. 원본 HTML, CSS, JavaScript, JSON 중 검사하는 기능에 필요한 파일을 사용한다. 동일한 경로, 1280×800 화면, 조작 순서와 목표로 양쪽을 검증했다.

| 프로젝트 | 수정 전 | 수정 후 | 확인한 동작 |
| --- | --- | --- | --- |
| [미슐당](https://github.com/rukka0808/misuldang_page) | [68f2c2f](https://github.com/rukka0808/misuldang_page/tree/68f2c2fa19d0b30a46589e7d36cd32870f901107) | [e960d31](https://github.com/rukka0808/misuldang_page/commit/e960d31bfb068ccbbbe4b4bdd08c6ce7b3356243) | 부산 매장 선택 후 대연본점 확인 |
| [iPAS 備考系統](https://github.com/sorryxx18/ipas-study) | [1208f3b](https://github.com/sorryxx18/ipas-study/tree/1208f3b9114c16281e927fd6da62304ff553c43f) | [84cd19c](https://github.com/sorryxx18/ipas-study/commit/84cd19c96bcda1052fd66fbcc3607ce58d25f996) | 기계학습 과목의 출제 빈도 상위 주제 표시 |
| [RepoHunter](https://github.com/smartnfe/repohunter) | [c1494a0](https://github.com/smartnfe/repohunter/tree/c1494a022a6d937a5c8158ab4fc26b80ff93b454) | [758243d](https://github.com/smartnfe/repohunter/commit/758243d9e94444e0bfe63dbc2376e552674811e9) | 저장소 이름으로 검색한 결과 표시 |
| [Match Centre](https://github.com/goofy-aah-vy/fifa-ps5-championship-2026) | [d7371aa](https://github.com/goofy-aah-vy/fifa-ps5-championship-2026/tree/d7371aacc1a94f39b675f53214e62d4042253466) | [41ea125](https://github.com/goofy-aah-vy/fifa-ps5-championship-2026/commit/41ea12501badf0591811a17ea4139db75f2ba0dc) | 대회명과 진행 단계 불러오기 |
| [错题管理智能体](https://github.com/00717joker/cuoti) | [bc59e91](https://github.com/00717joker/cuoti/tree/bc59e9161b68907ea607d4d64fb5a1143812e9ed) | [3f5bce6](https://github.com/00717joker/cuoti/commit/3f5bce61d35af69782863a5f562be730448569a2) | 문제 데이터가 로드된 뒤 복습과 완료 수치 확인 |
| [Diogo Silva Portfolio](https://github.com/diogo-costa-silva/webfolio-v1-vanilla) | [8e97ae1](https://github.com/diogo-costa-silva/webfolio-v1-vanilla/tree/8e97ae1a29233292831bcc3db8433b97f9a23075) | [0be951a](https://github.com/diogo-costa-silva/webfolio-v1-vanilla/commit/0be951a7554c5704b8261c7c4ac4a0d944a4cc4d) | 기본 목록 대신 실제 기술 목록 불러오기 |
| [SPECTRUM KCT Business School](https://github.com/maxieee/Spectrum-KCTBS) | [bf18ce9](https://github.com/maxieee/Spectrum-KCTBS/tree/bf18ce93b923205a1d53c92abfeecd3f77058457) | [1f481f2](https://github.com/maxieee/Spectrum-KCTBS/commit/1f481f27cefa7a6607084be21dd0e8ee6853f34a) | 학교 소개 화면에서 로딩 레이어 사라짐 |
| [1866 — Les Carnets du Sous-Sol](https://github.com/Rafikhsn91-ui/1866) | [2bd916b](https://github.com/Rafikhsn91-ui/1866/tree/2bd916b2a7a01189695eeaa74ee036d6959f1f22) | [ef13f3b](https://github.com/Rafikhsn91-ui/1866/commit/ef13f3bce5966e104a74ec385fd681ff6a234fbf) | 상품 소개 화면이 로딩 화면을 벗어나는지 확인 |
| [CookieClicker](https://github.com/marianmourlam/CookieClicker) | [823a367](https://github.com/marianmourlam/CookieClicker/tree/823a367db8b50748ebc3aabdc5a15a15459c0a84) | [a235e19](https://github.com/marianmourlam/CookieClicker/commit/a235e19cc7d7bb680091427ede2dd7ff206132ac) | 상점 업그레이드 항목과 가격 표시 |
| [Walmart Realty](https://github.com/WalmartRealty/Walmart-Realty) | [3053b28](https://github.com/WalmartRealty/Walmart-Realty/tree/3053b28abf67bd653ff4b7adf445a2ad43031530) | [b72e46f](https://github.com/WalmartRealty/Walmart-Realty/commit/b72e46f298c89e5263ad3c471adaa955f7b2b853) | 일리노이주 스털링 매물의 담당 중개 업체 표시 |
| [TaskFlow Cronómetro](https://github.com/emiliolangarica-maker/crown) | [369ca42](https://github.com/emiliolangarica-maker/crown/tree/369ca42def08378c7b9d76452d08c84cf2bfad29) | [1b84297](https://github.com/emiliolangarica-maker/crown/commit/1b8429768d7deb15a74d4ec3bdfa237c51dc08a0) | 스톱워치 일시 정지 후 초기화 버튼 유지 |

## 재현

Framepick 루트에서 실행한다. [파일 목록과 SHA-256](snapshots.json)에 각 버전의 저장소 숫자 ID, 커밋과 로컬 배치 경로가 있다. 서버는 127.0.0.1의 5860–5881 포트를 사용한다.

```sh
python3 evaluation/discovery_cases/ba/demo.py prepare
python3 evaluation/discovery_cases/ba/demo.py check
python3 evaluation/discovery_cases/ba/demo.py serve
```

다른 터미널에서 동일한 Playwright 검사를 두 번 실행한다. [기준 기록](preflight.json)과 조작 이력, 화면 판정이 일치해야 한다.

```sh
node evaluation/discovery_cases/ba/preflight.mjs
node evaluation/discovery_cases/ba/preflight.mjs
```

## 검증 범위

- 비동기 로드 10건 중 8건은 GitHub Pages와 같은 프로젝트 하위 경로에서 데이터가 화면에 표시되는지 확인한다. [기준 판정기](oracle.mjs)는 실제 화면과 관련 데이터 요청의 HTTP 200 응답을 대조하고 결과가 엇갈리면 검사를 중단한다. 상점은 수정 전 진입 스크립트 경로부터 잘못되어 데이터 요청 자체가 일어나지 않는다.
- 나머지 2건은 스크립트 문법 오류와 잘못된 리소스 경로로 도입 화면에서 멈추는 문제를 재현한다. 6초가 지나면 로딩 레이어가 사라지고 본문 제목이 보여야 한다.
- 상태 변경 1건은 스톱워치가 1초 이상 동작한 뒤 일시 정지해도 초기화 버튼이 유지되는지 확인한다.
- 매 실행마다 빈 Chromium 컨텍스트를 사용한다. 동일한 로컬 출처의 읽기 요청만 허용한다. 실제 인증·전송이나 외부 데이터 갱신, 미디어 재생과 장식 이미지는 평가 범위에서 제외한다. 테스트 중 DOM, 네트워크 응답이나 앱 타이머를 바꾸지 않는다.
- 이전 평가 이력과 수집 단계의 브라우저 탐색 기록까지 대조해 중복을 제외했다. 공개 저장소가 기반 모델 학습에 쓰였는지는 확인할 수 없다. 선택한 기능에서 수정 전후 차이를 재현한 표본이므로 전체 웹의 결함 발생률을 추정할 수 없다.
