# 그룹 aj · 대화상자, 하위 메뉴와 탐색 패널

공개 프로젝트 12개의 실제 수정 커밋과 첫 부모 커밋을 한 쌍씩 고정했다. 수정 전과 후에 같은 목표와 표시 크기를 사용한다. 24건의 검사 중 12건이 결함 사례, 12건이 해당 결함을 수정한 대조군이다.

| 프로젝트와 수정 커밋 | 검사 동작 | 수정 전 포트 | 수정 후 포트 |
| --- | --- | ---: | ---: |
| [Kiwi Landlord Empire](https://github.com/Chalkybones/Landlord-game/commit/b355479351d821a80b3d57ae5701a8efbfda15f8) | 게임 규칙 설명창을 키보드로 닫기 | 5260 | 5261 |
| [FFW Ahornberg](https://github.com/ffw-ahornberg/ffw-ahornberg.de/commit/e716acbf23b64f64d6481232fc5aa841ebbc3309) | 출동 기록 상세 사진창 닫기 | 5262 | 5263 |
| [Brad Allen](https://github.com/RenegadeJayhawk/RenegadeJayhawk.github.io/commit/8da36fd931df0f05e83645030e7ad72de5d83b5a) | 상단 문의 창의 첫 포커스 | 5264 | 5265 |
| [MacroFX Command Centre](https://github.com/rellis3/MacroFXModel/commit/7f21de907418cd76701af5c4be5538d15d28dffa) | 개인 메모장 창 닫기 | 5266 | 5267 |
| [AegisGuard Demo](https://github.com/chinchiang/SecurityWebsiteCGemini/commit/9023c482207f04d0718bf3987ee1197e5bafe513) | 데모 알림 창을 닫고 포커스 복귀 | 5268 | 5269 |
| [Navify](https://github.com/mattleapertree-droid/NAVIFYBUDDY/commit/5033fdee56f3f6391de1dc6c20c4178a8149fcf8) | 첫 화면에서 가입 양식 표시 | 5270 | 5271 |
| [Formulae](https://github.com/abhinavkarhale7-ctrl/Formulae/commit/5486f673117e7d49406ac131aac10d17ad61d4f4) | 새 항목 편집창 열기 | 5272 | 5273 |
| [ApexYard](https://github.com/me2resh/apexyard-site/commit/85f810601adc97a0479f79ac5da7b47a92db9d22) | 첫 방문 배너 닫기 | 5274 | 5275 |
| [ORFEUS](https://github.com/pu-orfe/orfeus/commit/a8ac61c387fcfe04a15c19907743b04db67b29a5) | 더보기 하위 메뉴로 키보드 이동 | 5276 | 5277 |
| [Vormiq](https://github.com/hmdovic/vormiq/commit/eed4145bbe3eea706b9a7cafb028be0bcd6b38bc) | 모바일 탐색 패널 닫기 | 5278 | 5279 |
| [Mirr](https://github.com/linaandwilliam-bot/mirr-website/commit/3aabe04a35fd839ee2c90effebe766bcc70bb2ea) | 모바일 탐색창으로 포커스 이동 | 5280 | 5281 |
| [Mbachu Emmanuel](https://github.com/emmanuelebube13/Portfolio/commit/6c9b64828c76591b348c429e05ff3739265941b1) | 모바일 내비게이션을 닫고 포커스 복귀 | 5282 | 5283 |

## 원본 준비와 검사

Framepick 루트에서 실행한다. 준비 과정은 GitHub에서 [고정된 파일](snapshots.json)을 받아 로컬 `artifacts/trace/aj`에 저장한다. 이미 확보한 원본은 파일명과 내용에 대한 SHA-256을 확인해 재사용한다.

```sh
python3 evaluation/discovery_cases/aj/demo.py prepare
python3 evaluation/discovery_cases/aj/demo.py check
python3 evaluation/discovery_cases/aj/demo.py serve
```

서버가 실행 중인 상태에서 다른 터미널에 다음 명령을 입력한다.

```sh
node evaluation/discovery_cases/aj/preflight.mjs
node evaluation/discovery_cases/aj/preflight.mjs
```

각 버전은 새 Chromium 컨텍스트에서 연다. 해당 포트의 로컬 GET 요청만 허용하고 WebSocket과 서비스 워커를 차단한다. [독립 검사](preflight.mjs)가 실제 클릭 및 키 입력으로 지정한 패널이 열리는지 확인하고, [판정 코드](oracle.mjs)에서 창 표시와 포커스 상태를 읽는다. 종료 애니메이션을 고려해 모든 사례에서 마지막 입력 후 같은 시간만큼 더 기다린다. 조작 흐름과 판정 근거가 [기준 기록](preflight.json)과 다르면 검사를 중단한다.

## 검사 범위

- Navify와 Formulae에서는 편집 양식이 보이는지까지만 확인한다. Formulae의 수정 전 파일은 원격 저장소에서부터 스크립트가 중간에 끊겨 있었다. 두 버전의 파일을 그대로 사용했다.
- ORFEUS는 작은 화면에서 Tab 키 다섯 번으로 더보기 항목에 도달한 다음 아래 방향키로 실제 첫 하위 링크로 이동하는지 확인한다.
- Ahornberg는 선택한 출동 기록의 창이 키보드로 닫히는지만 확인한다. 이미지 자체의 표시나 외부 API 동작은 평가하지 않는다.
- 로컬 정적 파일을 사용하며 입력 내용 저장, 가입, 알림 발송, 외부 요청, 결제는 수행하지 않는다.
