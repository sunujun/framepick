# 명령 창과 모바일 가이드의 키보드 동작

저장소 루트에서 Python 3.10 이상으로 실행한다.

```sh
python3 evaluation/discovery_cases/p/demo.py prepare
python3 evaluation/discovery_cases/p/demo.py check
python3 evaluation/discovery_cases/p/demo.py serve
```

- [Free for Creators 수정 커밋](https://github.com/skyzhao1223/free-for-creators/commit/c188d1d42cd9a40f3ca692d9c0bbeb4aee564f55)의 [수정 전](http://127.0.0.1:4970/)과 [수정 후](http://127.0.0.1:4972/)에서 명령 창의 포커스 복귀와 방향키 선택을 확인한다. 원본 HTML과 10개 분류의 데이터를 사용한다. 준비 스크립트는 원격 코드를 실행하지 않고 158개 항목을 배포 순서대로 합쳐 원본 빌드 결과와 해시를 비교한다.
- [Pandion Plots 수정 커밋](https://github.com/torryscott/pandion/commit/22843818c3e645a619fc30b48b6dd1fb6292ce5c)의 [수정 전](http://127.0.0.1:4974/)과 [수정 후](http://127.0.0.1:4976/)에서 모바일 목차를 Escape로 닫는 동작과 본문으로 이동하는 동작을 확인한다. 원본 웹 가이드와 이미지 15개를 사용하며, 섹션 이동은 브라우저의 스크롤이 끝날 때까지 최대 2초 기다린다.

`prepare`는 GitHub에서 고정된 두 버전을 받아 `artifacts/discovery/p`에 없는 사이트만 준비한다. `check`는 네트워크 없이 원본 파일의 상대 경로와 내용에 대한 SHA-256, 검사 시나리오와 판정 코드를 검증한다. `serve`는 네 서버를 로컬에 연다. 평가 브라우저에서는 외부 요청을 차단한다. 종료할 때는 Ctrl+C를 누른다.
