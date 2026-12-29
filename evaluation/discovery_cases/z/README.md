# The Thinking Specimen의 사이드바 키보드 탐색

[사이트 원본](https://github.com/nazeefba-ui/nazeefba.github.io)의 [직전 부모 커밋 b9724ef](https://github.com/nazeefba-ui/nazeefba.github.io/tree/b9724ef17da4de97d686e21875a638e1879c4b47)과 [접근성 개선 커밋 82f8e8f](https://github.com/nazeefba-ui/nazeefba.github.io/commit/82f8e8fd0b61ff78f35d6f699400fc37232b58c8)을 사용한다. GitHub에서 부모 관계와 원본 HTML 및 아이콘 8개를 대조했다. 기존 평가와 로컬 사이트 기록에 같은 커밋이나 저장소가 있는지도 확인했다. 모델의 사전학습 데이터는 확인할 수 없다.

## 재현

Framepick 루트에서 Python 3.10 이상으로 실행한다.

```sh
python3 evaluation/discovery_cases/z/demo.py prepare
python3 evaluation/discovery_cases/z/demo.py check
python3 evaluation/discovery_cases/z/demo.py serve
```

첫 준비에만 GitHub 연결이 필요하다. 스냅샷을 `artifacts/discovery/z`에 준비하고 각 상대 경로와 내용으로 계산한 SHA-256을 확인한다. 기존 자료가 다르면 덮어쓰지 않고 중단한다. `serve`는 [수정 전 페이지](http://127.0.0.1:5050/#about)와 [수정 후 페이지](http://127.0.0.1:5052/#about)를 로컬에서 제공한다. Ctrl+C로 종료한다.

Playwright와 Chromium을 설치한 별도 터미널에서 다음 명령으로 기준값을 대조할 수 있다.

```sh
node evaluation/discovery_cases/z/preflight.mjs
```

## 검사 범위

1280 × 800 데스크톱 화면에서 사이트가 제공하는 About 경로를 새로 열고 키보드로만 이동한다. 외부 요청을 차단하므로 원격 글꼴이 시스템 글꼴로 대체될 수 있다. 링크를 실행하거나 이메일을 보내지 않는다.

- 수정 전 사이드바의 Writing 항목은 클릭 핸들러만 있어 Tab으로 포커스를 받을 수 없었다. 수정 커밋에서 실제 링크로 바뀌었다. 사이트 이름과 본문 건너뛰기도 함께 변경돼 최종 순서는 이 변경들의 영향을 받는다.
- 정상 대조에서는 역방향으로 움직일 때 화면에 보이는 사이드바 Email 링크로 포커스가 이동하는지 확인한다. 숨겨진 모바일 메뉴의 동일 이름 링크에 도달하면 통과시키지 않는다.

요소 식별과 가시성을 따로 확인한다. 키보드 포커스 테두리의 시각적 품질은 평가 대상에 포함하지 않는다.

Playwright 직접 검사와 `audit/discovery.mjs`의 `openSession`에서 수정 전후의 포커스 판정 4건이 모두 일치했다. 기준 기록은 결함 1건과 정상 3건이다.
