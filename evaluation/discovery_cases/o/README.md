# 모바일 화면의 키보드 탐색 평가

공개 사이트 두 곳에서 수정 커밋과 바로 앞 부모 커밋을 고정했다. 각 버전에서 과거 결함과 정상 대조 경로를 하나씩 검사한다. 외부 사이트로 이동하거나 연락처를 전송하지 않는다.

## 실행 방법

저장소 루트에서 Python 3.10 이상으로 실행한다.

```sh
python3 evaluation/discovery_cases/o/demo.py prepare
python3 evaluation/discovery_cases/o/demo.py check
python3 evaluation/discovery_cases/o/demo.py serve
```

첫 실행은 GitHub에서 고정한 원본 파일을 받아 `artifacts/discovery/o/`에 저장한다. 기존 자료를 덮어쓰지 않는다. 두 번째 명령은 각 경로의 SHA-256과 평가 파일을 확인한다. 세 번째 명령은 로컬에만 서버를 열고 Ctrl+C로 종료한다.

| 원본 | 수정 전 | 수정 후 | 로컬 포트 순서 |
|---|---|---|---|
| [Kariri](https://github.com/M3X0H/kariri) | [28e60c1](https://github.com/M3X0H/kariri/commit/28e60c1efd4ecda6dc00c61e9d0a201d7d6c33f3) | [f1503b7](https://github.com/M3X0H/kariri/commit/f1503b74141a2c36ce7e451be21de4373110faef) | 4960 → 4962 |
| [Marketplace Legal Practice](https://github.com/zegizegic-star/-) | [04808c1](https://github.com/zegizegic-star/-/commit/04808c10e0f32ced183d80d48f050475e2273938) | [2053d6d](https://github.com/zegizegic-star/-/commit/2053d6d935b1b116feddc32c2c156a4c96549c02) | 4964 → 4966 |

## 기준과 한계

새 Chromium 페이지에서 390 × 844 화면으로 Tab과 Shift+Tab만 사용했다. 목표 문장과 기준 조작은 cases.json에서 분리했고 oracle.mjs는 실제 포커스와 요소 상태를 확인한다. 직접 실행한 Playwright 기록과 openSession 결과가 8건 모두 일치했다. 결함 2건과 정상 6건이다.

- Kariri는 메뉴가 닫혀 있어도 숨은 링크로 포커스가 들어가 언어 전환 버튼으로 이동하기 어려웠다. 수정본은 헤더 순서와 구성도 바뀌어 단일 변경 효과로 해석할 수 없다. 역방향으로 이동해 도입부의 LinkedIn 링크에 도달하는 경로는 양쪽 모두 정상이다.
- 법률 사이트는 본문 건너뛰기 링크가 숨겨져 첫 포커스가 로고에 갔다. 수정본은 건너뛰기 링크 다음에 로고로 이동한다. 역방향으로 하단의 개인정보 처리 동의 링크에 도달하는 경로는 양쪽 모두 정상이다.

이전에 확인한 로컬 사이트와 평가 기록에서 두 저장소가 발견되지 않았다. 모델 사전학습 데이터에 포함됐는지는 확인할 수 없다.

정상 대조의 판정 범위는 해당 링크가 실제 포커스를 받았는지까지다. Kariri 수정 전 버전에서는 역방향 이동 직후 LinkedIn 링크가 포커스를 받았지만 460ms 시점의 요소 가시성·화면 내 완전 노출 점검은 통과하지 않았다. 포커스 표시의 시각적 품질과 외부 링크의 연결 상태는 이 지표에서 평가하지 않는다.
