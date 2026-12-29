# 55 Malin Road 모바일 탐색 창

숙소 안내 사이트 [55 Malin Road](https://github.com/WeeTonyCooke/55malinroad)의 [수정 직전 커밋](https://github.com/WeeTonyCooke/55malinroad/tree/9fa5dbbdf3c949bd28df2723d5f0081d3a7bca85)과 [접근성 수정 커밋](https://github.com/WeeTonyCooke/55malinroad/commit/017500488fc1e6dc1735be0db9eae0bd192d8ba0)을 사용했다. 평가 코드와 기록만 이 폴더에 담았다. 원본 사이트의 정적 파일은 실행 시 GitHub에서 받아 로컬에만 보관한다.

## 재현 방법

Framepick 루트에서 Python 3.10 이상을 사용한다. 처음 준비하는 경우 GitHub에 접속할 수 있어야 한다.

```sh
python3 evaluation/discovery_cases/d/demo.py prepare
python3 evaluation/discovery_cases/d/demo.py check
python3 evaluation/discovery_cases/d/demo.py serve
```

`prepare`는 `artifacts/discovery/d`에 없는 파일과 사이트만 추가한다. `check`는 기준 파일의 일치 여부를 확인하고 각 사이트의 상대 경로와 파일 내용으로 계산한 SHA-256을 점검한다. 기존 폴더가 불완전하거나 파일이 다르면 덮어쓰지 않고 중단한다. `serve`는 검증 후 수정 전후 사이트를 127.0.0.1의 4791번과 4792번 포트에서 실행한다.

Playwright와 Chromium이 설치된 환경의 다른 터미널에서 기준 동작을 재현한다.

```sh
node evaluation/discovery_cases/d/preflight.mjs
```

## 확인한 동작

390 × 844 화면에서 외부 네트워크 요청을 차단했다. 메뉴가 먼저 화면에 보이는지 확인하고, 마지막에 메뉴 영역과 접근성 상태, 키보드 초점을 확인한다. 검사 중 예약이나 문의를 제출하지 않는다.

- 수정 전에는 Escape를 눌러도 탐색 창이 계속 보였다. 수정 후에는 창이 닫히고 여는 버튼에 초점이 있었다. 이 경로에서는 수정 전에도 여는 버튼에 초점이 남아 있었으므로 초점 문제를 별도의 결함으로 세지 않았다.
- 숙소의 야외 시설 안내를 선택한 뒤 탐색 창이 닫히는 동작은 두 버전 모두 정상이었다.

두 시나리오를 두 버전에서 실행한 4건 중 결함은 1건, 정상은 3건이다. 각 경로의 기준 동작은 `cases.json`에, 관찰 결과는 `preflight.json`에 기록했다. 이 수치는 AI 성능을 측정하기 전 확보한 비교 기준이다.

기존 Framepick의 사이트 평가, 비교, QA, 화면 탐색 기록에서 사이트 이름, 저장소 이름, 두 커밋 전체 ID를 검색해 중복 여부를 확인했다. 모델의 사전 학습에 노출됐는지는 알 수 없다.
