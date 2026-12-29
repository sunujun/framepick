# Talon Construction Company의 첫 포커스와 역방향 탐색

[Talon Custom Builders의 공개 사이트](https://github.com/Talon-Custom-Builders/talonconstruction)에서 실제 접근성 [수정 커밋 2c5fce5](https://github.com/Talon-Custom-Builders/talonconstruction/commit/2c5fce554500323800c4792098ee3c426a811562)과 [직전 부모 68d6ead](https://github.com/Talon-Custom-Builders/talonconstruction/tree/68d6eadb3c4512a58052cb79990f5fb9ff52d55e)을 비교한다. 커밋의 부모 관계와 두 버전에서 제공하는 파일 12개를 GitHub 원본과 대조했다. 각 버전에는 원본 HTML, CSS, JS와 로고 및 대표 사진 두 크기가 포함된다.

## 재현

Framepick 루트에서 Python 3.10 이상으로 실행한다. 최초 준비에는 GitHub 연결이 필요하다.

```sh
python3 evaluation/discovery_cases/s/demo.py prepare
python3 evaluation/discovery_cases/s/demo.py check
python3 evaluation/discovery_cases/s/demo.py serve
```

`prepare`는 기존 자료를 덮어쓰지 않고 `artifacts/discovery/s`에 없는 버전과 평가 파일을 준비한다. `check`는 각 스냅샷의 상대 경로와 내용으로 계산한 SHA-256 및 평가 파일을 확인한다. `serve`는 [수정 전](http://127.0.0.1:4988/)과 [수정 후](http://127.0.0.1:4990/)를 로컬에서 제공한다. Ctrl+C로 종료한다.

Playwright와 Chromium을 설치한 환경에서 서버를 유지한 채 별도 터미널에서 다음 명령을 실행한다.

```sh
node evaluation/discovery_cases/s/preflight.mjs
```

## 확인한 동작과 범위

390 × 844 Chromium 화면에서 새 페이지마다 키보드로만 포커스를 이동했다. 외부 요청은 차단했다. 전화 링크를 실행하거나 양식을 전송하지 않았다.

- 수정 전에는 첫 포커스가 회사 로고에 도달했다. 수정 후에는 헤더보다 먼저 본문 바로가기가 보이며 실제 본문을 가리킨다. 첫 포커스 자체가 기대 동작이므로 이 검사는 한 단계다.
- 역방향 탐색에서는 두 버전 모두 페이지 하단의 전화 링크에 도달했다. 같은 전화번호가 다른 위치에도 있어 현재 요소가 실제 하단 링크인지 확인했다.

직접 실행한 Playwright와 `audit/discovery.mjs`의 `openSession` 기록이 4건 모두 일치했다. 수정 커밋에는 색상과 글자 크기 등 다른 변경도 있다. 여기서는 포커스 도달과 해당 링크의 노출만 판정한다. 이전 평가와 로컬 사이트 기록에서 이 저장소나 커밋과 일치하는 항목은 없었다. 모델 사전학습 여부는 확인할 수 없다.
