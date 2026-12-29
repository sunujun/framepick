# 비동기 데이터와 로딩 화면

단일 부모 커밋의 원본 정적 자산만 같은 경로에 올린다. GitHub Pages의 하위 경로를 유지하고 별도 포트로 두 빌드를 분리했다. 외부 API 요청과 쓰기는 차단한다. 라우팅, 타이머, DOM, 응답 본문을 주입하지 않는다.

- CupVerse, Class 1-A, Sumaj Maki, AI Knowledge Hub는 경기·명단·강의·도구 데이터를 불러온 뒤 각 사용자가 선택한 화면의 항목을 본다.
- ProbBrain은 대시보드에서 초기 데이터에 의존하는 검색을 실행한다.
- WhatDatBird와 Spanish Rain은 별도 조작 없이 데이터가 도착하고 해당 내용이 표시되는지 본다.
- Lương Senpai와 AR Portfolio는 초기 화면을 가리던 로더가 사라지는지 본다. 이 두 건은 네트워크 오류와 구분한다.

처음 일곱 건은 브라우저에서 관측한 자료 요청의 성공 여부와 UI 결과를 대조한다. 기대한 200 응답과 표시 상태가 다르면 기준 검사를 중단한다. 마지막 두 건은 가운데 지점에서 실제로 클릭을 가로채는 요소와 남은 로더를 확인한다. 검사기는 이 절차, 정답과 화면 캡처를 제공받지 않는다.

저장소 루트에서 최초 준비는 `python3 evaluation/discovery_cases/at/demo.py prepare`, 검증은 `python3 evaluation/discovery_cases/at/demo.py check`, 실행은 `python3 evaluation/discovery_cases/at/demo.py serve`로 한다. 별도 터미널에서 `node evaluation/discovery_cases/at/preflight.mjs`를 실행한다. 원본 URL과 부모·수정 SHA는 [cases.json](cases.json), 경로 및 파일 트리 해시는 [snapshots.json](snapshots.json), 판정은 [preflight.json](preflight.json)에 있다.
