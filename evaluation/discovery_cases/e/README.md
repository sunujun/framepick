# FocusDrop 회귀 검사

[FocusDrop의 접근성 수정](https://github.com/jasperfishy/focusdrop/commit/6e741f7f7f5d9e0f41992cbced0a34cc3cbe54c7)과 [직전 커밋](https://github.com/jasperfishy/focusdrop/commit/6610d8331e27820a9a2c81b033f505e637bd446c)에서 원본 `index.html`을 가져온다. 입력 기록이나 계정 없이 사용할 수 있는 통계와 환경 설정 창을 검사한다.

저장소 루트에서 Python 3.10 이상으로 실행한다.

```sh
python3 evaluation/discovery_cases/e/demo.py prepare
python3 evaluation/discovery_cases/e/demo.py check
python3 evaluation/discovery_cases/e/demo.py serve
```

최초 준비 단계에서 GitHub에 접속한다. `artifacts/discovery/e`에 없는 파일만 준비하며 원본 해시가 다르면 중단한다. `check`는 네트워크 없이 두 사이트의 SHA-256과 검사 파일을 확인한다. `serve`는 수정 전 사이트를 [4793](http://127.0.0.1:4793/), 수정 후 사이트를 [4794](http://127.0.0.1:4794/)에서 연다. 별도 터미널에서 평가한 뒤 Ctrl+C로 서버를 종료한다.

통계 창을 Escape로 닫는 동작과 설정 창을 닫았을 때의 포커스 복귀를 검사한다. 정상 대조 사례는 통계 창의 닫기 버튼이다. 두 결함은 한 커밋에서 함께 수정됐다. 앱 설치, 백그라운드 알림, 서비스 워커는 검사하지 않는다.
