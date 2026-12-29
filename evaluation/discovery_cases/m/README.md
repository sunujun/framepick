# LUMEN Gallery 웹사이트 키보드 탐색

[수정 전](https://github.com/Stamir36/lumen-gallery/tree/b216178779603f0945e1aa101326160a23fdcca4/site)과 [접근성 수정 커밋](https://github.com/Stamir36/lumen-gallery/commit/fae25e8e93cd84cc54e4bade19a422ca768105a8)의 영문 제품 소개 페이지에서 스크린샷 확대 기능을 검사한다. Windows 앱 설치나 사진 업로드가 필요 없다.

저장소 루트에서 Python 3.10 이상으로 실행한다.

```sh
python3 evaluation/discovery_cases/m/demo.py prepare
python3 evaluation/discovery_cases/m/demo.py check
python3 evaluation/discovery_cases/m/demo.py serve
```

`prepare`는 GitHub의 원본 HTML과 연결된 스크립트, 스타일, 이미지 등 버전별 10개 파일을 `artifacts/discovery/m`에 준비한다. 기존 디렉터리의 파일은 덮어쓰지 않는다. `check`는 네트워크 없이 상대 경로와 파일 내용의 SHA-256, 시나리오와 판정 코드를 대조한다. `serve`는 [수정 전](http://127.0.0.1:4938/#screenshots)과 [수정 후](http://127.0.0.1:4940/#screenshots)를 로컬에서 실행한다. Ctrl+C로 서버를 종료할 수 있다.

두 버전 모두 사진 미리보기에서 Tab을 눌렀을 때 포커스가 창 안에서 순환하는지 확인한다. 정상 대조 경로는 오른쪽 화살표로 다음 이미지로 이동하는 동작과 Escape로 설정 미리보기를 닫고 원래 썸네일로 포커스를 돌리는 동작이다. 버전별로 스크린샷의 배열 순서가 달라서 원본 이미지 파일로 대상을 구분한다.
