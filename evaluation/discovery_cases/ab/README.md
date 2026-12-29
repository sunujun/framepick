# K to Career와 Krishnasankar 모바일 메뉴

공개 저장소의 실제 수정 커밋과 직전 리비전을 동일한 목표로 비교한다. 원본 HTML, CSS, JS를 그대로 사용한다. 기존 평가와 사이트 비교 자료에서 저장소 이름과 도메인, 수정 커밋 해시를 검색해 중복 여부를 확인했다. 기반 모델 사전 학습에 포함되었는지는 알 수 없다.

| 프로젝트 | 수정 전 | 수정 후 | 로컬 포트 |
| --- | --- | --- | --- |
| [K to Career](https://github.com/rmz9dkfy5f-pixel/k-to-career-website) | [f886fef](https://github.com/rmz9dkfy5f-pixel/k-to-career-website/tree/f886fef6b59b4cdf6af784cf685d5a284afc07eb) | [5e5413d](https://github.com/rmz9dkfy5f-pixel/k-to-career-website/commit/5e5413d8d2723c74096993a74040990fcad40a5f) | 5070 → 5072 |
| [Krishnasankar](https://github.com/krishnasankar/krishnasankar.github.io) | [85313a9](https://github.com/krishnasankar/krishnasankar.github.io/tree/85313a9415977f17daf2e6969a0e85b2ebaea89d) | [536f937](https://github.com/krishnasankar/krishnasankar.github.io/commit/536f9373cdc4a3800bc0b3a9a9ecd6a8788e3b83) | 5074 → 5076 |

## 재현

Framepick 루트에서 Python 3.10 이상을 사용한다. 최초 준비 시 GitHub 연결이 필요하다.

```sh
python3 evaluation/discovery_cases/ab/demo.py prepare
python3 evaluation/discovery_cases/ab/demo.py check
python3 evaluation/discovery_cases/ab/demo.py serve
```

`prepare`는 `artifacts/discovery/ab` 아래에 빠진 자료를 내려받고 `check`는 평가 파일 내용과 각 스냅샷의 상대 경로 및 내용으로 계산한 SHA-256을 검증한다. 기존 자료가 다르면 덮어쓰지 않고 중단한다. `serve`는 127.0.0.1에만 서버를 연다.

Playwright와 Chromium을 설치한 별도 터미널에서 `node evaluation/discovery_cases/ab/preflight.mjs`로 기준 동작을 재현한다. 브라우저의 외부 요청을 차단하며 각 목표마다 새 세션을 연다. 메뉴를 열고 링크가 실제로 보이는지 확인한 뒤 마지막 상태를 판정한다.

## 범위

- K to Career는 390 × 844에서 Escape로 메뉴가 닫히고 메뉴 버튼에 초점이 돌아오는지 확인한다. 정상 대조에서는 교육 성과 소개 제목을 확인한다.
- Krishnasankar는 480 × 844에서 Escape로 메뉴가 닫히는지 검사한다. 정상 대조에서는 기술 소개 제목을 확인한다. 390px에서 기존 페이지의 가로 넘침으로 메뉴 버튼이 눌리지 않아 두 리비전 모두 480px로 고정했다.
- 페이지 내 이동 과제는 메뉴가 닫히고 원하는 제목이 실제로 화면에 보일 때만 통과한다. 두 사이트에서 동일 유형의 결함을 다뤘으므로 독립적인 결함 종류의 수와 프로젝트 수는 구분해야 한다.

이전에 검토한 Stocastico는 원본의 페이지 전환에서 Chromium이 간헐적으로 InvalidStateError를 보고해 사전 검증을 통과하지 못했다. 해당 자료는 모델 평가에 사용하지 않았다.
