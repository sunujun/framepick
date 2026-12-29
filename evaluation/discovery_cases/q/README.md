# Voces con Color 모바일 내비게이션

[Voces con Color](https://github.com/sgutz96/USBInvestigacion_VocesConColor)의 스페인어 수업 목록 페이지에서 모바일 메뉴의 동작을 비교한다. 실제 저장소의 [수정 직전 커밋](https://github.com/sgutz96/USBInvestigacion_VocesConColor/tree/603cf9de68adae00d7f4ce63be366d6d05fbe20f)과 [수정 커밋](https://github.com/sgutz96/USBInvestigacion_VocesConColor/commit/f9f712c1d159631915d8d48e776b1d67864a6eb5)을 사용한다. HTML, CSS와 탐색 스크립트는 원본을 그대로 사용한다.

Framepick의 기존 평가 기록과 로컬 실험 자료에서 저장소 이름, 도메인, 수정 커밋을 검색했다. 같은 저장소를 평가한 기록은 찾지 못했다. 기반 모델 사전 학습에 포함되었는지는 알 수 없다.

## 실행

Framepick 루트에서 실행한다. 처음 준비할 때는 Python 3.10 이상과 GitHub 연결이 필요하다.

```sh
python3 evaluation/discovery_cases/q/demo.py prepare
python3 evaluation/discovery_cases/q/demo.py check
python3 evaluation/discovery_cases/q/demo.py serve
```

`prepare`는 빠진 파일과 스냅샷만 `artifacts/discovery/q`에 추가한다. `check`는 평가 파일의 복사본과 각 스냅샷의 SHA-256을 검증하며 기존 데이터가 다르면 중단한다. `serve`는 검증 후 로컬 장치에서만 접속 가능한 두 서버를 연다.

| 버전 | 시작 화면 |
|---|---|
| 수정 전 | http://127.0.0.1:4980/clases.html |
| 수정 후 | http://127.0.0.1:4982/clases.html |

별도의 터미널에서 Playwright와 Chromium으로 아래 명령을 실행한다.

```sh
node evaluation/discovery_cases/q/preflight.mjs
```

## 기준 판정

390 × 844 화면에서 외부 요청을 차단하고 `openSession`으로 각 동작을 독립 실행한다. 메뉴 링크가 실제로 노출되었는지 첫 동작 뒤에 확인한다. 최종 화면과 요소의 노출 상태, 초점을 `oracle.mjs`로 검사한 결과를 `preflight.json`과 대조한다.

- 수정 전에는 Escape를 눌러도 화면을 덮은 메뉴가 남아 있고 메뉴 버튼이 가려져 있었다. 수정 후에는 메뉴가 닫히고 메뉴를 열었던 버튼에 초점이 돌아왔다.
- 정상 대조로 참여자 페이지로 이동한다. 두 버전 모두 메뉴가 닫히고 목적지 제목인 ‘Personas del Proyecto’가 화면에 보였다.

기준 판정은 결함 1건, 정상 3건이다. 두 과제는 같은 메뉴를 사용하므로 서로 다른 사이트에서 수집한 사례로 계산하지 않는다.
