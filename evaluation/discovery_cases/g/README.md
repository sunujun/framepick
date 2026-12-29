# JLJ Homepage 접근성 회귀 검사

공개 홈페이지의 [수정 전 커밋](https://github.com/jasonlamardjones/jasonlamardjones.github.io/commit/750e35b7e9f86cfe0339f2763c18e34b30f318dc)과 [접근성 수정 커밋](https://github.com/jasonlamardjones/jasonlamardjones.github.io/commit/ec20a5bab45c28612d43e883b854336072d6bade)에 동일한 네 가지 기대 동작을 적용한다. 두 결함은 같은 커밋에서 수정됐다.

- 데스크톱에서는 번역 도움말을 닫은 뒤 포커스가 돌아오는지와 Escape로 창을 닫을 수 있는지 검사한다.
- 모바일 크기에서는 탐색 메뉴가 Escape와 메뉴 토글에 각각 어떻게 반응하는지 검사한다. Chromium의 터치 화면 에뮬레이션을 사용한다.

저장소 루트에서 Python 3.10 이상으로 실행한다.

```sh
python3 evaluation/discovery_cases/g/demo.py prepare
python3 evaluation/discovery_cases/g/demo.py check
python3 evaluation/discovery_cases/g/demo.py serve
```

`prepare`는 버전당 HTML·CSS·JS와 이미지 등 원본 12개를 GitHub에서 받아 `artifacts/discovery/g`에 없는 사이트만 준비한다. 기존 파일이 다르면 중단한다. `check`는 네트워크 없이 상대 경로와 파일 내용에 대한 SHA-256 및 시나리오·판정 파일의 일치를 검사한다. `serve`는 [수정 전](http://127.0.0.1:4818/)과 [수정 후](http://127.0.0.1:4816/) 사이트를 로컬에서 실행한다. 별도 터미널에서 검사를 마치고 Ctrl+C로 종료한다.

평가 브라우저에서는 분석 스크립트 등 외부 요청을 차단한다. 번역 안내 창만 검사하며 외부 번역 서비스로 페이지를 보내지 않는다.
