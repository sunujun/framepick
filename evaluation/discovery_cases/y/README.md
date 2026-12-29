# Arth Atelier 모바일 메뉴

[Arth Atelier](https://github.com/mudani33/Arth-New)의 [수정 직전 커밋](https://github.com/mudani33/Arth-New/tree/77bf7fb4725acb0f24414424c00709d3b1e13a4a)과 [실제 링크 수정 커밋](https://github.com/mudani33/Arth-New/commit/6def2f7bcf866b298f514b4455c6007ef839c94e)을 비교한다. 로컬 스냅샷은 원본의 HTML, CSS와 JS를 그대로 사용한다. 기존 평가, QA, 로컬 실험 기록의 CSV, JSON, JSONL, Markdown에서 저장소와 도메인, 커밋 해시를 검색해 중복 여부를 확인했다. 모델 사전 학습에 포함되었는지는 알 수 없다.

## 재현

Framepick 루트에서 Python 3.10 이상을 사용한다. 처음 준비할 때는 GitHub 연결이 필요하다.

```sh
python3 evaluation/discovery_cases/y/demo.py prepare
python3 evaluation/discovery_cases/y/demo.py check
python3 evaluation/discovery_cases/y/demo.py serve
```

`prepare`는 `artifacts/discovery/y`에 없는 파일과 스냅샷만 준비한다. `check`는 평가 자료의 복사본과 각 사이트의 모든 상대 경로와 파일 내용으로 계산한 SHA-256을 검증한다. 기존 자료와 다르면 중단한다. `serve`는 검증 후 로컬 장치에서만 접근 가능한 서버를 연다.

- 수정 전 http://127.0.0.1:5040/traceability.html
- 수정 후 http://127.0.0.1:5042/traceability.html

별도의 터미널에서 Playwright와 Chromium으로 `node evaluation/discovery_cases/y/preflight.mjs`를 실행한다.

## 판정 기준과 범위

390 × 844 모바일 화면에서 실제 메뉴 링크가 노출됐는지 확인한다. 최종 판정은 메뉴 링크가 닫혔고 올바른 페이지 제목이 화면에 나타났을 때만 통과한다. 주소나 외부 이미지 로딩 여부로 판정하지 않는다. `openSession`의 외부 연결 차단으로 CDN 사진과 영상, 웹 폰트는 표시되지 않을 수 있다.

- 수정 전 ‘Shop All’은 홈페이지의 추천 컬렉션으로 연결되어 분류 필터가 보이지 않았다. 수정 후 ‘Shop’은 전체 목록으로 연결된다. ‘Shop’ 제목과 의류 분류 필터가 모두 보이는지 검사한다. 두 버전에서 메뉴의 링크 문구가 바뀌었으므로 최초 경로를 그대로 재생하는 테스트에서는 식별자가 다를 수 있다.
- 브랜드 소개를 선택하면 두 버전에서 ‘Where Heritage Meets the Hand’ 제목이 보여야 한다.

두 목표를 각각 두 버전에서 확인한 기준 결과는 결함 1건과 정상 3건이다. 두 목표는 같은 프로젝트 안에서 동일한 모바일 메뉴를 사용한다. 수정 전 홈페이지는 메뉴 버튼이 화면 오른쪽을 벗어나 390px에서 일반 클릭으로 열리지 않았다. 이 영향을 배제하고 같은 커밋에서 링크가 수정된 소재 추적 페이지에서 두 검사를 시작한다.
