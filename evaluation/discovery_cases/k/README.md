# Chris Son Portfolio의 모바일 탐색

[공개 사이트 저장소](https://github.com/chrissoncpa/chrissoncpa.github.io)에서 [수정 직전 커밋](https://github.com/chrissoncpa/chrissoncpa.github.io/tree/54384ce597b1abdc0d686b8914b36c31ff29055b)과 [Escape 동작을 고친 접근성 수정 커밋](https://github.com/chrissoncpa/chrissoncpa.github.io/commit/5c20a2b9944bfd32d22d3a5dcd75f3093445d3ae)을 비교한다. 평가 코드만 이 디렉터리에 둔다. 사이트는 최초 실행 시 원본 HTML, CSS, JavaScript와 정적 자산을 GitHub에서 내려받아 로컬에서 실행한다. 사이트에 연결된 이력서 PDF는 사용하지 않는다.

## 재현

Framepick 루트에서 Python 3.10 이상을 사용한다. 처음 준비할 때는 GitHub 접속이 필요하다.

```sh
python3 evaluation/discovery_cases/k/demo.py prepare
python3 evaluation/discovery_cases/k/demo.py check
python3 evaluation/discovery_cases/k/demo.py serve
```

`prepare`는 `artifacts/discovery/k`에 없는 평가 파일과 버전만 추가한다. `check`는 평가 파일을 원본과 대조하고 정렬한 상대 경로와 파일 내용으로 계산한 버전별 SHA-256을 검사한다. 기존 자료가 다르면 덮어쓰지 않고 중단한다. `serve`는 검증 후 127.0.0.1에서 수정 전 사이트를 4930번, 수정 후 사이트를 4932번 포트에 연다.

Playwright와 Chromium이 설치된 별도 터미널에서 기준 동작을 재현한다.

```sh
node evaluation/discovery_cases/k/preflight.mjs
```

390 × 844 모바일 화면에서 `audit/discovery.mjs`의 `openSession`으로 원본 사이트를 조작한다. 각 화면에서 실제 대상이 하나뿐인지 확인하고 조작 기록과 최종 판정을 `preflight.json`과 대조한다. 외부 요청은 차단한다.

## 판정 근거

- 탐색 메뉴 안의 첫 링크에 초점이 있는지 확인한 뒤 Escape 동작을 검사한다. 수정 전에는 메뉴가 열려 있고 초점이 링크에 남았다. 수정 후에는 메뉴가 접히고 초점이 메뉴를 연 요소로 돌아왔다.
- 작업 사례로 이동하는 경로는 두 버전 모두 메뉴가 닫히고 해당 영역의 제목이 화면에 들어왔다.

이 사이트는 HTML `details`와 `summary`로 탐색 메뉴를 구성한다. Chromium에서는 메뉴가 접혀도 내부 요소의 사각형이 남을 수 있다. 판정 시 `details.open`과 내부 메뉴의 `checkVisibility()`를 함께 확인한다.

두 경로를 두 버전에서 실행한 기준값은 총 4건이며 결함 1건, 정상 3건이다. 이 단계에서는 모델을 실행하지 않는다. 신규 여부는 Framepick의 기존 평가와 로컬 QA, 비교 기록의 CSV, JSON, JSONL, Markdown에서 저장소 이름과 커밋 ID를 검색해 확인했다. 사전 학습에 포함됐는지는 알 수 없다.
