# Sundara Investment Group 모바일 메뉴

[Sundara Investment Group](https://github.com/khalifa420x/Sundara-Investment-Group)의 [변경 직전 버전](https://github.com/khalifa420x/Sundara-Investment-Group/tree/68c06249a01fa43d0087aefd2cc1cd6c85b7f9c0)과 [모바일 내비게이션 수정 커밋](https://github.com/khalifa420x/Sundara-Investment-Group/commit/eb90c8d5d3269c62c3ee8172855f94cb031a4219)을 비교한다. 사이트 원본의 HTML, CSS와 JS를 사용한다.

기존 평가와 로컬 실험 자료에서 저장소 이름, 도메인, 수정 커밋을 검색했을 때 일치하는 기록은 없었다. 모델 사전 학습 포함 여부는 알 수 없다.

## 실행

Framepick 루트에서 최초 준비 시 Python 3.10 이상과 GitHub 연결이 필요하다.

```sh
python3 evaluation/discovery_cases/v/demo.py prepare
python3 evaluation/discovery_cases/v/demo.py check
python3 evaluation/discovery_cases/v/demo.py serve
```

기존 파일을 덮어쓰지 않고 `artifacts/discovery/v`에 필요한 파일을 준비한다. 상대 경로와 파일 내용으로 계산한 SHA-256을 확인한 뒤 루프백에서만 서비스한다.

- 수정 전 http://127.0.0.1:5010/
- 수정 후 http://127.0.0.1:5012/

Playwright와 Chromium을 설치한 별도 터미널에서 `node evaluation/discovery_cases/v/preflight.mjs`로 기준 동작을 다시 확인한다.

## 판정

390 × 844 크기의 화면에서 외부 요청을 차단하고 각 동작을 독립 실행한다. 메뉴 링크가 실제로 보였는지 확인한 뒤 스크롤과 제목의 표시 효과가 끝날 시간을 둔다. 메뉴가 닫히고 목적지 제목이 화면에 보이는지 두 조건을 확인한다.

- 수정 전 모바일 메뉴의 Portfolio 링크는 존재하지 않는 #portfolio를 가리켜 제목이 보이지 않았다. 수정 후 #rentals로 이동해 임대 매물 제목을 확인했다.
- 정상 대조로 두 버전에서 공통으로 제공하는 매입 절차 안내를 확인했다. 모두 메뉴가 닫히고 해당 제목이 표시됐다.

기준 판정은 결함 1건, 정상 3건이다. 두 과제는 같은 프로젝트의 메뉴를 사용한다.
