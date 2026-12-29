# 그룹 ad · 대화상자 닫기와 키보드 포커스

각 프로젝트의 실제 수정 커밋과 첫 번째 부모 커밋에서 정적 파일을 가져온다. 두 버전에 같은 기대 동작과 대조 동작을 적용한다.

| 프로젝트와 수정 커밋 | 수정 전 | 수정 후 |
|---|---|---|
| [GS Sandhu Portfolio](https://github.com/gssdesign/Portfolio/commit/d2dcbe50b229ec5c1a642d2f3f53bf5d756020fd) | http://127.0.0.1:5090/#work | http://127.0.0.1:5092/#work |
| [KASH Training Platform](https://github.com/kashish101997/kash-training-2026/commit/55d3aa035ed64a8d8d41a8e902e4ea4515089b74) | http://127.0.0.1:5094/ | http://127.0.0.1:5096/ |

저장소 루트에서 아래 명령을 순서대로 실행한다. `prepare`는 기존 파일을 덮어쓰지 않으며 `check`는 파일명과 내용의 SHA-256을 대조한다.

```sh
python3 evaluation/discovery_cases/ad/demo.py prepare
python3 evaluation/discovery_cases/ad/demo.py check
python3 evaluation/discovery_cases/ad/demo.py serve
```

서버를 유지한 채 다른 터미널에서 `node evaluation/discovery_cases/ad/preflight.mjs`를 실행한다. 독립 기준 경로로 대화상자가 열렸는지 확인한 뒤 마지막 조작 결과를 판정한다. 최초 실행은 `artifacts/discovery/ad/preflight.json`을 생성하고 이후 실행은 그 기록과 일치해야 한다.

매번 새 Chromium 세션에서 실행한다. 필요한 원본 페이지와 스크립트, 스타일 파일을 수정 없이 제공한다. 평가 중 외부 요청을 차단하므로 외부 글꼴과 애니메이션 라이브러리, 사례와 무관한 일부 사진은 로드되지 않는다. 운동 내역은 입력하거나 저장하지 않는다.
