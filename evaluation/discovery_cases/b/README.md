# 공개 UI 컴포넌트 검증용 원본

두 프로젝트의 공식 예제에서 키보드 탐색과 포커스 복귀를 확인합니다. 각 프로젝트의 과거 결함 한 건과 대조 동작 한 건을 수정 전후에 각각 검증합니다. 총 8건 중 결함은 2건입니다. 같은 예제를 반복 사용하므로 이를 서로 다른 8개 제품의 결과로 해석할 수 없습니다.

| 원본 | 수정 전 | 수정 후 | 로컬 포트 |
| --- | --- | --- | --- |
| [W3C ARIA Authoring Practices](https://github.com/w3c/aria-practices) | [dc1ed44](https://github.com/w3c/aria-practices/tree/dc1ed44e7fad6509d27df5a82c200a86739ebb32/examples/menubar/menubar-1) | [15b87d9](https://github.com/w3c/aria-practices/commit/15b87d9dbe97639d077c2e0f79179bb6dc70dc1b) | 4773, 4774 |
| [Scott O’Hara의 Accessible Modal Window](https://github.com/scottaohara/accessible_modal_window) | [6f82773](https://github.com/scottaohara/accessible_modal_window/tree/6f8277356c4427a3d5dbb37b7a7756710dfbc9ec) | [74af0f9](https://github.com/scottaohara/accessible_modal_window/commit/74af0f97505d5d64a0feb9397b519a6c0290cd2a) | 4783, 4784 |

첫 번째 프로젝트의 두 커밋은 연속된 버전입니다. 두 번째 프로젝트의 [첫 수정](https://github.com/scottaohara/accessible_modal_window/commit/18f3fd305a62bda596f0cb2f9b26ae612e64dc48)에서는 창이 닫힌 직후 자바스크립트 오류가 발생했습니다. 이 오류까지 수정한 같은 날의 후속 버전을 사용했습니다. 사이의 [속성 이름 변경](https://github.com/scottaohara/accessible_modal_window/commit/2de345a)은 다른 예제에 해당합니다.

## 로컬 실행

저장소 루트에서 Python 3.10 이상으로 실행하세요.

```sh
python3 evaluation/discovery_cases/b/demo.py prepare
python3 evaluation/discovery_cases/b/demo.py check
python3 evaluation/discovery_cases/b/demo.py serve
```

1. `prepare`는 필요한 원본 파일만 GitHub에서 가져옵니다. 각 디렉터리의 상대 경로와 파일 내용을 해시로 대조한 뒤 `artifacts/discovery/b`에 설치합니다. 기존 파일이 다르면 중단합니다.
2. `check`는 네트워크 없이 네 버전의 파일과 평가용 시나리오, 판정 코드를 확인합니다.
3. `serve`는 루프백 주소에서만 실행됩니다. Ctrl+C로 중지합니다. 모델 추론은 별도 평가 단계에서 실행합니다.

## 평가 범위

- `cases.json`의 `goal`은 조작 순서를 제공하지 않습니다. `steps`는 별도 기준 경로를 재현할 때 사용합니다.
- `oracle.mjs`는 URL이나 버전을 읽지 않고 실제 포커스된 요소와 열린 메뉴, 경고창 상태를 확인합니다.
- 공식 예제의 HTML과 자바스크립트는 변경하지 않았습니다. Playwright 검증 중에는 다른 출처의 요청을 차단했습니다. 외부 스타일시트와 구형 브라우저용 inert 폴리필은 불러오지 않았습니다. 직접 브라우저로 방문하면 이 요청이 발생할 수 있습니다.
- 기존 로컬 사이트 자료 142개, 과거 QA 및 연속 탐색 기록 93개, 앞선 평가 정의 5개와 로컬 화면 및 웹 실행 메타데이터 13건에서 저장소명과 관련 경로, 커밋 식별자가 일치한 이력은 없었습니다. 모델의 사전학습 자료에 포함됐는지는 확인할 수 없습니다.

각 원본과 함께 [W3C Software and Document License](https://github.com/w3c/aria-practices/blob/15b87d9dbe97639d077c2e0f79179bb6dc70dc1b/LICENSE.md) 및 [MIT License](https://github.com/scottaohara/accessible_modal_window/blob/74af0f97505d5d64a0feb9397b519a6c0290cd2a/LICENSE)를 보존합니다.
