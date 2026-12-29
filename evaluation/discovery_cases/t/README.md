# Halo Quotes 키보드 접근성 검사

공개 웹사이트의 [수정 전 소스](https://github.com/AndyTheNerd/Halo-Quotes/tree/c05da9a6505a491f7b978dee4f6955e0cbc69281)와 [접근성 수정 커밋](https://github.com/AndyTheNerd/Halo-Quotes/commit/19dcd9a8ce7c21c2d10e9e4e1ad0f65d598b3057)을 로컬에서 비교한다. 사이트가 새로고침마다 무작위로 고르는 문구는 판정에 사용하지 않는다.

저장소 루트에서 Python 3.10 이상으로 실행한다.

```sh
python3 evaluation/discovery_cases/t/demo.py prepare
python3 evaluation/discovery_cases/t/demo.py check
python3 evaluation/discovery_cases/t/demo.py serve
```

`prepare`는 GitHub에서 버전당 원본 19개를 받아 기존 파일을 덮어쓰지 않고 준비한다. `check`는 네트워크 없이 파일 경로와 내용의 SHA-256, 시나리오 및 판정 파일을 비교한다. `serve`는 [수정 전](http://127.0.0.1:4992/)과 [수정 후](http://127.0.0.1:4994/)를 로컬에서 연다. 검사를 마치면 Ctrl+C로 서버를 종료한다.

각 검사는 새 Chromium 컨텍스트에서 페이지를 연 직후 시작한다. 키보드만 사용하며 외부 네트워크와 서비스 워커는 차단한다. 포커스가 실제로 어디에 있고 화면에 보이는지 DOM과 요소의 위치로 확인한다.
