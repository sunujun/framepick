# Singh Studio와 CS Equity AI의 모바일 탐색

각 사이트의 실제 수정 커밋과 바로 전 리비전에서 사용자 목표 두 개씩을 검증한다. 로컬에 내려받은 원본 페이지와 스크립트를 수정하지 않는다. 이 폴더에는 평가에 필요한 기록과 재현 코드만 포함한다.

| 프로젝트 | 수정 전 | 수정 후 | 로컬 포트 |
|---|---|---|---|
| [Singh Studio](https://github.com/singh-studio/studio-website) | [6618b5e](https://github.com/singh-studio/studio-website/tree/6618b5e8b8324c0ece99ab356e10d14a1ad6d22f) | [2a73fa5](https://github.com/singh-studio/studio-website/commit/2a73fa56a6a23347ef6b0d4ee9d39d790db4a014) | 4950 → 4952 |
| [CS Equity AI](https://github.com/MathCosine/csequityaiweb) | [9d2cffe](https://github.com/MathCosine/csequityaiweb/tree/9d2cffe0fdc7a94ce929111da34de5388b7b92ab) | [66b7ea2](https://github.com/MathCosine/csequityaiweb/commit/66b7ea2acf44432f4fd8ce54a4af9aaa7a382737) | 4954 → 4956 |

기존 Framepick 사이트 비교, QA, 평가 자료의 CSV, JSON, JSONL, Markdown에서 저장소 이름과 도메인, 커밋 ID를 검색해 중복 여부를 확인했다. 사전 학습에 포함됐는지는 알 수 없다.

## 재현

Framepick 루트에서 Python 3.10 이상을 사용한다. 최초 준비에는 GitHub 연결이 필요하다.

```sh
python3 evaluation/discovery_cases/n/demo.py prepare
python3 evaluation/discovery_cases/n/demo.py check
python3 evaluation/discovery_cases/n/demo.py serve
```

`prepare`는 `artifacts/discovery/n`에 없는 파일과 버전만 추가한다. `check`는 평가 파일을 대조하고 각 사이트의 상대 경로와 파일 내용으로 계산한 SHA-256을 확인한다. 기존 데이터가 다르면 덮어쓰지 않고 중단한다. `serve`는 검증 후 127.0.0.1에만 서버를 연다.

Playwright와 Chromium이 준비된 별도 터미널에서 기준 동작을 재현한다.

```sh
node evaluation/discovery_cases/n/preflight.mjs
```

`audit/discovery.mjs`의 `openSession`을 사용해 390 × 844 모바일 화면에서 외부 요청을 차단하고 동작을 확인한다. 링크가 실제 화면에 있고 그 중심을 누를 수 있는지 검사한다. 최종 기록은 `preflight.json`과 대조한다.

## 판정 기준과 관찰 범위

- Singh Studio의 메뉴에서 첫 링크에 초점을 둔 상태로 Shift+Tab을 누르면 수정 전에는 메뉴 밖으로 초점이 이동했다. 수정 후에는 마지막 링크로 이동했다. 메뉴를 연 직후에는 두 버전 모두 여는 버튼에 초점이 남아 있었기 때문에 첫 링크에 실제로 초점이 왔는지 확인하고 역방향 이동을 검사한다. 작업 사례를 선택하면 두 버전 모두 메뉴가 닫히고 해당 영역의 제목이 보였다.
- CS Equity AI의 메뉴에서 수정 전에는 Escape를 눌러도 링크가 계속 보였다. 수정 후에는 메뉴가 닫히고 여는 버튼에 초점이 있었다. 교육 과정 일정으로 이동하면 두 버전 모두 새 페이지의 메뉴가 접히고 목적지 제목이 보였다.

기준 판정은 총 8건 중 결함 2건과 정상 6건이다. 모델을 실행하기 전에 브라우저로 확인한 결과다.
