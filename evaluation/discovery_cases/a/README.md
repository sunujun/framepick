# UXID Lab 모바일 내비게이션

[UXID Lab 홈페이지](https://uxid.ca/)의 [수정 전 커밋](https://github.com/User-Experience-and-Interaction-Design/uxid.ca/tree/17aa254253e1bfedfed382f6d3f635ee8485aa6a)과 [수정 커밋](https://github.com/User-Experience-and-Interaction-Design/uxid.ca/commit/46dc139bfebdc7bb0f1a488c3dade462b37aac19)을 비교한다. 원본은 UXID LAB의 [MIT 라이선스](https://github.com/User-Experience-and-Interaction-Design/uxid.ca/blob/46dc139bfebdc7bb0f1a488c3dade462b37aac19/LICENSE)로 배포된다. 각 버전의 정적 파일과 라이선스를 그대로 내려받는다.

## 재현

Framepick 루트에서 Python 3.10 이상으로 실행한다. 처음 준비할 때는 GitHub에 연결한다.

```sh
python3 evaluation/discovery_cases/a/demo.py prepare
python3 evaluation/discovery_cases/a/demo.py check
python3 evaluation/discovery_cases/a/demo.py serve
```

`prepare`는 `artifacts/discovery/a`에 누락된 파일과 버전만 추가한다. `check`는 평가 파일을 대조하고 정렬한 상대 경로와 각 파일의 SHA-256으로 만든 버전별 해시를 확인한다. 기존 파일이 다르면 덮어쓰지 않고 중단한다. `serve`는 검증을 통과한 두 버전을 127.0.0.1의 4771번과 4772번 포트에 각각 연다.

Playwright와 Chromium을 준비한 후 별도 터미널에서 기준 경로를 확인한다.

```sh
node evaluation/discovery_cases/a/preflight.mjs
```

검증 브라우저는 외부 리소스 요청을 차단한다. 메뉴 동작은 홈페이지에 포함된 코드가 처리한다. 각 버전에서 메뉴가 실제로 열리는지 확인하고 마지막 화면에서 메뉴 영역과 확장 상태를 함께 읽는다. 기준 동작은 `audit/journey.mjs`의 조작 가능한 요소 목록을 거쳐 실행한다.

세 시나리오를 두 버전에서 실행한 결과는 총 6건이다. 섹션 이동과 키보드 닫기에서 수정 전 두 건의 결함을 재현했다. 두 증상 모두 같은 수정 커밋에서 해결됐다. 메뉴 버튼으로 다시 접는 동작은 두 버전 모두 정상이었다. 버전별 버튼 이름이 달라 각 경로의 실제 조작 기록을 따로 보관한다.

기존 노출 여부는 기존 사이트 평가, 비교, QA 및 화면 탐색 기록의 CSV, JSON, JSONL, Markdown 파일에서 도메인, 프로젝트 이름, 두 리비전 전체 문자열을 검색해 확인했다. 모델의 사전 학습에 포함됐는지는 알 수 없다.
