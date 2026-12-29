# 2DATO 홈페이지의 키보드 탐색

[2DATO](https://github.com/2DATO/landing-page-2-dato)의 [수정 전 부모 커밋](https://github.com/2DATO/landing-page-2-dato/tree/2ba904f4019f769a17461a4a7206924597b81f16)과 [내비게이션 개편 커밋](https://github.com/2DATO/landing-page-2-dato/commit/d162cda13a8f8cc5dcba5bc97faef1b488e67d70)을 고정했다. GitHub에서 부모 관계와 원본 파일 11개를 대조했다. 기존 평가와 로컬 사이트 기록에서 저장소와 커밋 중복을 찾지 못했다.

Framepick 루트에서 Python 3.10 이상으로 실행한다.

```sh
python3 evaluation/discovery_cases/u/demo.py prepare
python3 evaluation/discovery_cases/u/demo.py check
python3 evaluation/discovery_cases/u/demo.py serve
```

최초 준비는 GitHub 연결이 필요하다. 스냅샷을 `artifacts/discovery/u`에 준비하고 내용과 경로의 SHA-256을 확인한다. 기존 자료는 덮어쓰지 않는다. [수정 전](http://127.0.0.1:4996/)과 [수정 후](http://127.0.0.1:4998/)를 로컬로 제공한다. 종료는 Ctrl+C다.

별도 터미널에서 Playwright와 Chromium으로 기준을 재확인할 수 있다.

```sh
node evaluation/discovery_cases/u/preflight.mjs
```

390 × 844 모바일 화면에서 외부 요청을 차단하고 키보드만 사용했다. 첫 Tab에서 수정 전에는 로고로 이동했고 수정 후에는 본문으로 연결된 바로가기가 보였다. 역방향 탐색에서는 두 버전 모두 하단 팀 소개 링크에 도달했다. Playwright와 `openSession`의 판정이 4건 모두 일치했다.

수정본은 탐색 메뉴 전체를 개편했다. 평가 대상은 포커스 순서와 해당 링크의 가시성이다. 이 프로젝트는 새 표본이지만 이전 프로젝트에서도 비슷한 접근성 문제를 검사한 적이 있다.
