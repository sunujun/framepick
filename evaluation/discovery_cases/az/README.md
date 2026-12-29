# 검색과 필터 동작의 검증 조건

이전 후보 선별 과정에서 브라우저로 조작했던 세 저장소를 제외하고 이번 평가에서 처음 조작한 공개 저장소 11개에서 수정 커밋과 바로 앞의 단일 부모 커밋을 비교했다. 저장소별로 같은 동작과 판정 조건을 적용했다. 왼쪽 포트에서 문제를 재현하고 오른쪽 포트에서 정상 동작을 확인할 수 있다.

| 프로젝트 | 수정 전 | 수정 후 | 로컬 포트 | 검사 목적 |
| --- | --- | --- | --- | --- |
| [FPL Points Dashboard](https://github.com/chuongt1311-droid/fpl-points-framework) | [827adc8](https://github.com/chuongt1311-droid/fpl-points-framework/tree/827adc8012fa039cf6762b2b1c86ccf1c9cdd223) | [8b884f6](https://github.com/chuongt1311-droid/fpl-points-framework/commit/8b884f6379f23605dae8c0bb0eb064272dddd0e1) | 5830 · 5831 | 선수 검색 결과가 없을 때 안내 표시 |
| [Joe Freedman Writing](https://github.com/joefreedmanportfolio/joefreedmanportfolio.github.io) | [4628588](https://github.com/joefreedmanportfolio/joefreedmanportfolio.github.io/tree/46285882dffdf841d129363861dd9b24b53dd638) | [c7b0a7f](https://github.com/joefreedmanportfolio/joefreedmanportfolio.github.io/commit/c7b0a7f7df1863b165fa76f890308b41cda84ffc) | 5832 · 5833 | 글 목록에서 시 작품만 표시 |
| [FestiveCart](https://github.com/aacho04/festivecart) | [16e0365](https://github.com/aacho04/festivecart/tree/16e0365844614b2d6d57a68f65ebf582a42a20e9) | [c81d414](https://github.com/aacho04/festivecart/commit/c81d4143a493d414602919efa29fe47ea486c549) | 5834 · 5835 | 상품 카테고리에서 신발만 조회 |
| [Penn Carey Law AI Resources](https://github.com/pennai-law/penn-law-ai-resources) | [c23bc91](https://github.com/pennai-law/penn-law-ai-resources/tree/c23bc918eb587e017a3182c76236f72c26e04006) | [bdcd831](https://github.com/pennai-law/penn-law-ai-resources/commit/bdcd8318dd37cf219e5cb0c5c5ebfcc6c79b8f2b) | 5836 · 5837 | 검색 결과에 읽기 쉬운 탭 이름 표시 |
| [Hamza Shabbir](https://github.com/mhamzase/mhamzase.github.io) | [5821ece](https://github.com/mhamzase/mhamzase.github.io/tree/5821ecec80d48f6567b5ad21c8fc586db1c351c1) | [9e6cd68](https://github.com/mhamzase/mhamzase.github.io/commit/9e6cd68ef5a9f7ea230617ba11ae5c7abc5d0c64) | 5838 · 5839 | 분류별 작품을 모두 표시하면 더 보기 버튼 숨기기 |
| [Seoul Girl’s Edit](https://github.com/leehee-dotcom/morangie) | [1125582](https://github.com/leehee-dotcom/morangie/tree/112558223ad71aad3d11230ab6e36065b90e4800) | [c138440](https://github.com/leehee-dotcom/morangie/commit/c1384408909ef1b7c3d06fc22b7e750b18c5597d) | 5840 · 5841 | 식품에 속한 글과 예고 카드만 표시 |
| [Casino of the World Blog](https://github.com/strazdo55/casinooftheworld) | [d89c015](https://github.com/strazdo55/casinooftheworld/tree/d89c015dbca9b531ca17f186cbd6ae96244ee928) | [7ab7088](https://github.com/strazdo55/casinooftheworld/commit/7ab7088ec4751aa1033c41c9468719a7fc11478e) | 5842 · 5843 | 주제를 선택해도 나머지 분류 버튼 유지 |
| [AzhAI](https://github.com/faizulhasson5-sudo/azhai) | [780a4af](https://github.com/faizulhasson5-sudo/azhai/tree/780a4af15d30f50359010864c5da4ae072d06879) | [d8d81cf](https://github.com/faizulhasson5-sudo/azhai/commit/d8d81cf6a87247582d1ea297a789d6045636d25f) | 5844 · 5845 | 도구 검색 결과 카드가 투명하게 남는 문제 |
| [AWS DE Study Library](https://github.com/sai-kumar-reddy-korsapati/aws-de) | [6530db1](https://github.com/sai-kumar-reddy-korsapati/aws-de/tree/6530db1bea8ca88a9cac46d6da81b3268d363b61) | [eb49a9f](https://github.com/sai-kumar-reddy-korsapati/aws-de/commit/eb49a9fb354de4972ae51c29b32afd981285b8c2) | 5846 · 5847 | 분야 선택 후 학습 가이드 검색 |
| [New India Expert Tailoring](https://github.com/ranjithvettayan/new-india-expert-tailoring) | [be65bf2](https://github.com/ranjithvettayan/new-india-expert-tailoring/tree/be65bf25f0729c290888a34f7cbb66cfba35c963) | [2d5c2bc](https://github.com/ranjithvettayan/new-india-expert-tailoring/commit/2d5c2bcf2c4593cd57caa1d7c67437d52ba2a7bb) | 5848 · 5849 | 여러 용도로 분류된 리넨 원단 찾기 |
| [TOP Supplies & Infrastructures](https://github.com/saintjulienwidemayeur-max/top-supplies) | [04abb69](https://github.com/saintjulienwidemayeur-max/top-supplies/tree/04abb698c75df36a4eb54d68e9bff1768292cfa9) | [cd49dd4](https://github.com/saintjulienwidemayeur-max/top-supplies/commit/cd49dd46495248631e2135c1cda05475302fc8a4) | 5850 · 5851 | 배터리 품목만 제품 목록에 표시 |

## 재현

Framepick 루트에서 Python 3, Node.js, Playwright Chromium을 사용한다. GitHub에서 원본 정적 파일을 준비하는 첫 단계에만 외부 연결이 필요하다.

```sh
(cd evaluation/discovery_cases/az && shasum -a 256 -c SHA256SUMS)
python3 evaluation/discovery_cases/az/demo.py prepare
python3 evaluation/discovery_cases/az/demo.py check
python3 evaluation/discovery_cases/az/demo.py serve
```

다른 터미널에서 아래 명령을 두 차례 실행한다. 각 실행에서 22개 버전을 깨끗한 브라우저 세션으로 열고 [기준 기록](preflight.json)과 대조한다.

```sh
node evaluation/discovery_cases/az/preflight.mjs
node evaluation/discovery_cases/az/preflight.mjs
```

## 확인한 범위

- [목표와 사용자 동작](cases.json)을 기준으로 [판정 함수](oracle.mjs)가 렌더링된 항목의 개수·분류·이름과 버튼 및 안내 문구의 노출 여부를 검사한다.
- [파일 목록](files.json)에 명시된 커밋은 검사 화면의 원본 HTML·JS·CSS 및 필요한 JSON과 대체 이미지를 가져온다. 나머지 프로젝트는 커밋 아카이브의 정적 파일을 사용한다. 저장 위치는 `artifacts/plancheck/az/pinned/`이며 상대 경로와 파일 내용을 [SHA-256 목록](snapshots.json)과 대조한다.
- 브라우저는 1280 × 868 Chromium이며 외부 통신과 제출 요청은 차단한다. 원격 서버, 상품 구매, 원본 이미지 품질은 평가하지 않았다.
- 각 프로젝트에서 확인된 문제를 한 건으로 집계한다. 숨김 처리와 CSS 표시 규칙의 충돌처럼 여러 저장소에서 반복되는 원인도 있으므로 프로젝트 수와 결함 원인 수는 다를 수 있다.
