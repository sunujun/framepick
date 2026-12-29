# 연속 탐색 평가에 사용한 네 프로젝트

원본의 수정 전후 커밋을 각각 실행한다. 11개 경로를 두 버전에서 검사한 22건 중 결함 6건, 정상 16건을 확인했다. Tempo의 결함 3건은 같은 커밋에서 해결된 서로 다른 증상이다.

## 로컬에서 실행하기

저장소 루트에서 Python 3.10 이상과 Node.js, npm을 사용한다. 최초 준비에는 GitHub와 npm 접속이 필요하다. 외부 프로젝트의 소스와 생성된 파일은 이 폴더에 포함하지 않았다.

```sh
python3 evaluation/journey_cases/snapshots.py prepare
python3 evaluation/journey_cases/snapshots.py check
python3 evaluation/journey_cases/snapshots.py serve
```

- `prepare`는 `artifacts/journeys` 아래에 빠진 시나리오 파일과 사이트 디렉터리만 만든다. 기존 파일이 다르거나 일부만 남은 사이트는 덮어쓰지 않고 중단한다. 필요한 경우 해당 디렉터리를 따로 보관한 뒤 다시 실행한다.
- `check`는 네트워크나 빌드 없이 시나리오와 판정 파일을 대조한다. 각 사이트에서는 상대 경로와 파일 내용의 SHA-256을 정렬해 합친 해시를 최초 실험본과 비교한다.
- `serve`는 같은 검사를 거쳐 127.0.0.1에만 서버를 연다. 이 터미널을 열어 두고 별도 터미널에서 기준 경로와 평가를 실행한다. 종료는 Ctrl+C다. 원본 사이트에는 외부 리소스가 있을 수 있으므로 평가 브라우저에서는 외부 요청을 차단한다.

## 실험본 출처

| 그룹 | 프로젝트와 수정 커밋 | 수정 전 → 후 포트 | 검증 경로 |
| --- | --- | --- | --- |
| `a/fresh/folio` | [Engineering Portfolio](https://github.com/IkramJeelani/portfolio/commit/344f667032973269d27811d1b43daaffed56a3ae) | 4757 → 4758 | `/` 모바일 메뉴와 페이지 내 이동 |
| `b` | [a11y-dialog](https://github.com/KittyGiraudel/a11y-dialog/commit/8fd7a7f063b4eda0f50ec78cd8f7c9a327205837) | 4753 → 4754 | `/dialog/` 도움말과 상위 대화상자의 Escape 처리 |
| `b` | [GLightbox](https://github.com/biati-digital/glightbox/commit/7bc74f941d2d6df9c1eb1b7d2e517a70e1f37589) | 4753 → 4754 | `/gallery/#examples` 사진 선택 후 Tab 포커스 |
| `c/fresh` | [Tempo](https://github.com/ksdisch/stopwatch/commit/f4767e568dfdba3d76d1812e627ced524a94e566) | 4761 → 4762 | `/` 기록과 프리셋 창 닫기, 포커스 복원 |

각 그룹의 `cases.json`에 두 커밋의 전체 ID, 화면 크기, 사용자 목표, 기준 동작이 있다. `oracle.mjs`는 기준 동작을 실행한 뒤 실제 DOM과 포커스를 읽어 판정한다. 자율 탐색에는 기준 동작과 판정 코드를 전달하지 않는다.

Engineering Portfolio와 Tempo는 원본 정적 사이트, GLightbox는 원본 데모와 배포 파일을 쓴다. a11y-dialog는 두 버전 모두 [동일한 공식 테스트 페이지와 스타일](https://github.com/KittyGiraudel/a11y-dialog/tree/fb0a5b06da2c433466b834da36a3bf7a8ee82de7/cypress/fixtures)을 사용한다. 각 버전의 TypeScript 소스를 `esbuild@0.25.5`와 `focusable-selectors@0.8.1`로 빌드해 비교한다.
