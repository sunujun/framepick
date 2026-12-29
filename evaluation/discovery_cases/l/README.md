# Montucky Moonshine 모바일 FAQ 검증

[원본 저장소](https://github.com/ksksrbiz-arch/montucky-moonshine-proposal)의 [수정 전 버전](https://github.com/ksksrbiz-arch/montucky-moonshine-proposal/commit/e4018c9a6f29d7473159b84482ba4f61a1b43b0c)과 [접근성 수정 버전](https://github.com/ksksrbiz-arch/montucky-moonshine-proposal/commit/c975cb8ff5c9a93a50e22af7f13d658d683ffe84)에서 모바일 FAQ 페이지의 실제 탭 순서를 비교합니다.

수정 전에는 메뉴가 닫혀 있어도 키보드 포커스가 화면 밖 메뉴의 링크에 멈췄습니다. 수정 후에는 메뉴 토글 다음으로 첫 질문에 포커스가 이동합니다. 메뉴 토글 자체에 키보드로 접근할 수 있는지는 두 버전에서 정상 대조군으로 확인합니다. 두 경로가 시작 부분을 공유하므로 독립된 결함 두 건으로 집계하지 않습니다.

저장소 루트에서 Python 3.10 이상과 Git, tar를 사용합니다.

```sh
python3 evaluation/discovery_cases/l/demo.py prepare
python3 evaluation/discovery_cases/l/demo.py check
python3 evaluation/discovery_cases/l/demo.py serve
```

처음에는 GitHub에서 해당 버전의 HTML, CSS와 JavaScript를 가져와 SHA-256을 대조합니다. 기존 파일과 다르면 덮어쓰지 않습니다. 검증 경로와 판정 코드는 `cases.json`과 `oracle.mjs`에 있습니다. `check`는 오프라인으로 실행됩니다. `serve`는 [수정 전](http://127.0.0.1:4934/faq.html)과 [수정 후](http://127.0.0.1:4936/faq.html) 화면을 로컬에 엽니다.

390 × 844 크기의 Chromium에서 Tab으로만 검증합니다. 장식용 이미지와 외부 웹폰트는 제외했습니다. 실제 휴대폰이나 터치 동작의 결과는 포함하지 않습니다.
