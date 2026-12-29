# Hailey Device Repair 모바일 탐색 검증

[공개 저장소](https://github.com/Mangomangoman1/HDR-Industrial)의 [수정 전 커밋](https://github.com/Mangomangoman1/HDR-Industrial/tree/0c40742b1823a8111619088cc052fae54ef7c257)과 [키보드 접근성 수정 커밋](https://github.com/Mangomangoman1/HDR-Industrial/commit/5830cad58806a2c81fa665ab3e049191a6b8fb86)을 각각 실행한다. 원본 사이트의 HTML과 스타일을 바꾸지 않고 비교한다. 사이트 파일은 최초 준비 시 GitHub에서 내려받아 로컬에만 보관한다.

## 실행

Framepick 루트에서 Python 3.10 이상을 사용한다.

```sh
python3 evaluation/discovery_cases/i/demo.py prepare
python3 evaluation/discovery_cases/i/demo.py check
python3 evaluation/discovery_cases/i/demo.py serve
```

`prepare`는 `artifacts/discovery/i`에 누락된 평가 파일과 버전만 추가한다. `check`는 평가 파일을 원본과 대조하고 두 버전의 정적 파일 경로와 내용을 SHA-256으로 검증한다. 기존 데이터가 다르면 중단한다. `serve`는 검증을 마친 사이트를 127.0.0.1에서 실행한다. 수정 전은 4920번, 수정 후는 4922번 포트다.

Playwright와 Chromium을 준비한 뒤 다른 터미널에서 기준 경로를 확인한다.

```sh
node evaluation/discovery_cases/i/preflight.mjs
```

이 검사는 Framepick의 실제 브라우저 세션인 `audit/discovery.mjs`의 `openSession`을 사용한다. 모바일 화면 크기는 390 × 844다. 각 메뉴가 처음에는 접혀 있고 조작 후 열린 상태가 되는지 검증한다. 마지막으로 화면에 남은 결과와 실제 조작 기록을 `preflight.json`과 대조한다.

## 수동으로 확인할 수 있는 기준

- **키보드로 닫기** — 수정 전에는 Escape를 눌러도 메뉴가 펼쳐진 채 남아 있었다. 수정 후에는 메뉴가 닫히고 여는 버튼에 초점이 있었다. 두 버전 모두 버튼에 초점이 있었으므로 초점 문제를 별도 결함으로 세지 않았다.
- **수리 비용 안내** — 두 버전 모두 메뉴에서 수리 비용 안내를 선택하면 메뉴가 닫히고 해당 섹션이 화면에 들어왔다. CSS 스크롤이 끝날 시간을 주고 실제 영역 위치를 측정한다.

수정 전에는 토글의 `aria-expanded` 속성이 없으므로 두 버전 모두 실제 메뉴가 레이아웃에 남아 있는지 확인한다. 4건의 기준 판정은 결함 1건과 정상 3건이다. 모델의 예측은 이 단계에 포함되지 않는다.

기존 Framepick 사이트 비교, QA, 화면 탐색 평가의 CSV, JSON, JSONL, Markdown을 저장소 이름과 두 커밋 전체 ID로 검색해 중복을 확인했다. 모델 사전 학습 데이터의 포함 여부는 알 수 없다.
