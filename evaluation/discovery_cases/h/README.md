# 공개 웹 앱 두 곳의 결함 재현

[Okane App 수정 내역](https://github.com/education-tools-hash/for-all-children-to-learn/commit/55ee4900febffb2f103e7e917042438a176dac17)과 [Ratna Jagadeesh 포트폴리오 수정 내역](https://github.com/ratnajagadeesharava/ratnajagadeesharava.github.io/commit/dc124d7cbc68205f178ae3c93a20b41e5d25f5ba)의 각 커밋과 직전 버전을 사용합니다. 두 사이트 모두 HTML과 필요한 정적 파일을 수정 없이 가져옵니다. 원본은 각 저작자의 저장소에서 내려받습니다.

| 프로젝트 | 결함 | 정상 대조 | 수정 전 / 후 포트 |
| --- | --- | --- | --- |
| Okane App | 학습 기록 창을 Escape로 닫을 때 포커스 복귀 누락 | 사용 설명 창 닫기 | 4826 / 4822 |
| Ratna Jagadeesh Portfolio | 웹 개발 기술 탭이 선택돼도 목록이 투명하게 남음 | 빠른 탐색 팝업 닫기 | 4828 / 4824 |

Python 3.10 이상에서 저장소 루트 기준으로 실행합니다.

```sh
python3 evaluation/discovery_cases/h/demo.py prepare
python3 evaluation/discovery_cases/h/demo.py check
python3 evaluation/discovery_cases/h/demo.py serve
```

최초 준비 시 GitHub에서 정해진 버전의 파일을 받습니다. 설치 경로는 `artifacts/discovery/h`입니다. 기존 파일의 SHA-256이 다르면 덮어쓰지 않고 중단합니다. `check`는 오프라인으로 실행할 수 있습니다. `serve`는 루프백에만 바인딩하고 Ctrl+C로 종료합니다.

영문 기대 동작과 별도 기준 경로는 `cases.json`에 있습니다. `oracle.mjs`는 활성 요소와 실제 가시성을 확인합니다. 기술 목록은 선택됐더라도 조상 요소의 불투명도가 0이면 보이지 않는 것으로 판정합니다. Chromium으로 재현한 8건 중 원본 결함은 2건입니다. 일본어 학습 앱과 영어 포트폴리오 두 곳의 지정 경로를 대상으로 한 결과입니다.
