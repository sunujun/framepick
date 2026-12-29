# Hans Cho 모바일 탐색 회귀 검사

[공개 사이트](https://hanscho.com/)의 [수정 전 소스](https://github.com/hansbbans/personal-site/tree/d11291eda2d15baab8b7937141682378fdf7895c)와 [접근성 수정 커밋](https://github.com/hansbbans/personal-site/commit/c99a6a0e72033d4dac80b67a44051753b1daabb3)에서 원본 홈페이지와 스타일, 스크립트 3개를 사용한다. 계정과 외부 서비스 없이 실행할 수 있다.

저장소 루트에서 Python 3.10 이상으로 아래 명령을 실행한다.

```sh
python3 evaluation/discovery_cases/r/demo.py prepare
python3 evaluation/discovery_cases/r/demo.py check
python3 evaluation/discovery_cases/r/demo.py serve
```

준비 단계는 GitHub에서 원본 파일을 내려받아 `artifacts/discovery/r`에 없는 사이트만 만든다. `check`는 네트워크 없이 원본 파일의 상대 경로와 내용에 대한 SHA-256 및 시나리오·판정 파일을 대조한다. `serve`는 [수정 전](http://127.0.0.1:4984/)과 [수정 후](http://127.0.0.1:4986/) 사이트를 로컬에 연다. 검사를 마치면 Ctrl+C로 종료한다.

Chromium에서 390×844 화면과 터치 환경을 설정하고 외부 폰트·분석 스크립트 요청을 차단한다. 페이지를 열자마자 키보드로 이동하는 경우와 메뉴를 연 다음 키보드로 닫는 경우를 각각 확인한다. 판정에는 화면에 표시된 요소의 실제 위치와 포커스, 메뉴의 펼침 상태를 사용한다.
