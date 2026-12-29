# VTC Visualizer와 Maio OS 회귀 검사

저장소 루트에서 Python 3.10 이상으로 실행한다. 두 프로젝트 모두 정적 페이지여서 별도 빌드가 필요 없다.

```sh
python3 evaluation/discovery_cases/c/demo.py prepare
python3 evaluation/discovery_cases/c/demo.py check
python3 evaluation/discovery_cases/c/demo.py serve
```

- `prepare`는 고정된 GitHub 커밋에서 원본 파일 6개를 받아 `artifacts/discovery/c`에 없는 사이트만 준비한다. 해시가 다르면 중단하며 기존 사이트와 검사 파일은 덮어쓰지 않는다.
- `check`는 네트워크 없이 원본 파일의 상대 경로와 바이트를 SHA-256으로 검증하고 `cases.json`과 `oracle.mjs`도 대조한다.
- `serve`는 검증 후 네 사이트를 127.0.0.1에서 실행한다. 다른 터미널에서 평가하고 종료할 때 Ctrl+C를 누른다.

| 프로젝트와 수정 커밋 | 수정 전 → 후 포트 | 평가 범위 |
| --- | --- | --- |
| [VTC Visualizer](https://github.com/manricheon/vtc-visualizer/commit/3184cf8bd037658c7a44ddc9005d72434080a20f) | 4775 → 4776 | 직접 입력 창의 키보드 탐색과 포커스 복귀 |
| [Maio OS](https://github.com/targetpraks/targetpraks.github.io/commit/cdbc9e6e7279be14a178a4b3dc84213ac1ae5ef5) | 4785 → 4786 | 프로젝트 목록 창과 필터의 키보드 동작 |

다섯 경로를 각각 수정 전후에 검사한다. 평가 브라우저는 외부 요청을 차단한다. VTC의 외부 차트 라이브러리는 로드되지 않으므로 차트 렌더링은 평가 범위에서 제외했다. Maio OS에는 약 2.8초의 시작 애니메이션이 있으며 키보드 입력으로 건너뛸 수 있다.
