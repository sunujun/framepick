# 그룹 ag · 대화상자와 모바일 탐색 영역의 키보드 동작

공개 저장소 11곳에서 수정 커밋과 첫 번째 부모 커밋을 한 쌍으로 고정했다. 같은 사용자 동작을 두 버전에서 실행해 결함 11건과 수정 후 정상 동작 11건을 확인한다. 서로 다른 프로젝트에서 같은 종류의 문제가 나타난 경우도 포함한다.

| 저장소와 수정 커밋 | 검사 동작 | 수정 전 | 수정 후 |
|---|---|---|---|
| [305 Luxury Rentals](https://github.com/johsian/305Luxury/commit/8170501a10ceaf7cf8c05f1b149fa49c13fd4a28) | 상담 채팅창을 닫고 열기 버튼으로 복귀 | http://127.0.0.1:5160/ | http://127.0.0.1:5161/ |
| [ESPRESSO](https://github.com/tom-gibbs/ESPRESSO/commit/ed528d50fa88bc65cb99ee5da0f4d1c1c3b980ae) | 동기화 설정 창 닫기 | http://127.0.0.1:5162/ | http://127.0.0.1:5163/ |
| [Patricio Salazar-Lopez Portfolio](https://github.com/PatricioSal/portfolio/commit/d7f843befee635597b44a02c35e4d6b9b8d7e6db) | SAPI 프로젝트 창의 닫기 버튼과 포커스 복귀 | http://127.0.0.1:5164/ | http://127.0.0.1:5165/ |
| [LawnQuote](https://github.com/sb187960/LawnQuote/commit/4e29d65c544105abe0782dc3be2cc572b4ee6d99) | 항공 지도 측정 창 닫기 | http://127.0.0.1:5166/ | http://127.0.0.1:5167/ |
| [LLM-Chess](https://github.com/yydsdbc/LLM-Chess/commit/704fe606257bcba921a99879fa597870234edd42) | 중국 장기 대국 설정에서 포커스 복귀 | http://127.0.0.1:5168/ | http://127.0.0.1:5169/ |
| [心雲基金會](https://github.com/yunamail7-pixel/textwork/commit/15dd2285414f5d5ce1147ce72a4f6a9491b25fbe) | 급식 지원 이야기 상세 창으로 포커스 이동 | http://127.0.0.1:5170/ | http://127.0.0.1:5171/ |
| [Personae Workspace](https://github.com/multimccp00/personae-workspace/commit/11f60bdc8e8907e9eb75f4e06911b996e917dae3) | 초기 설정 건너뛰기 후 환경설정 닫기 | http://127.0.0.1:5172/ | http://127.0.0.1:5173/ |
| [The Wonga Cup](https://github.com/NotSuchABigMac/wonga-cup/commit/175d9985a0e88151f8dd896acd52ccba2d258b9e) | 첫 방문 동의 창에서 키보드로 닫기 | http://127.0.0.1:5174/ | http://127.0.0.1:5175/ |
| [Luna Executive Chauffeurs](https://github.com/LunaExecTrans/luna-website/commit/7f75caf60e9fa950ddc387ee521f8369b97886b2) | 모바일 메뉴에서 역방향 이동 시 포커스 유지 | http://127.0.0.1:5176/ | http://127.0.0.1:5177/ |
| [Badathala Jaisurya Portfolio](https://github.com/jaisurya93945/portfolio/commit/78955c480ad0227adb00410136a028ecf57391b7) | 모바일 메뉴를 키보드로 닫기 | http://127.0.0.1:5178/ | http://127.0.0.1:5179/ |
| [Court Procedure Algorithm Guide](https://github.com/Ranzlappen/court-procedure-guide/commit/96a2503c8aef05ea11070f7fe295a41cc5f9c031) | 모바일 목차 사이드바 닫기 | http://127.0.0.1:5180/ | http://127.0.0.1:5181/ |

## 실행 방법

Framepick 루트에서 다음 명령을 순서대로 실행한다. 준비 단계에서 GitHub의 고정된 파일만 읽어 `artifacts/keyboard/ag/`에 저장한다. 파일명과 내용의 SHA-256을 함께 확인한다. 이미 있는 파일이 다르면 중단한다.

```sh
python3 evaluation/discovery_cases/ag/demo.py prepare
python3 evaluation/discovery_cases/ag/demo.py check
python3 evaluation/discovery_cases/ag/demo.py serve
```

서버를 유지한 채 다른 터미널에서 두 번 실행한다.

```sh
node evaluation/discovery_cases/ag/preflight.mjs
node evaluation/discovery_cases/ag/preflight.mjs
```

각 검사마다 새 Chromium 세션을 열고 외부 요청을 차단한다. 동일한 동작으로 실제 창을 열었는지 먼저 확인하고 DOM 표시 상태와 `document.activeElement`로 결과를 판정한다. 수정 전 결함과 수정 후 정상 동작을 재현해야 통과한다. 매번 실제 조작 순서와 포커스 판정을 [기준 기록](preflight.json)과 대조한다. 고정한 소스 목록과 해시는 [snapshots.json](snapshots.json)에서 확인할 수 있다.

## 검사 범위와 한계

- 홈페이지의 HTML 및 로컬 스크립트와 스타일을 원본 그대로 제공한다. 외부 글꼴, 이미지, 지도 타일, 서버 API 등은 검사 범위에서 제외했다. LawnQuote는 지도 창의 개폐만 확인한다.
- The Wonga Cup은 첫 화면에서 Tab을 두 번 눌러 동의 창의 선택지에 포커스가 있을 때 Escape를 누른다. 음원을 가져오거나 재생하지 않는다.
- 心雲基金會는 이야기 상세 창이 열릴 때 포커스가 창 안으로 들어가는지만 확인한다. 다른 키 동작이 함께 수정됐다고 전제하지 않는다.
- Patricio Salazar-Lopez의 SAPI 사례는 두 버전에서 같은 프로젝트를 여는 버튼에 서로 다른 문구가 사용된다. 각 버전의 접근 가능한 이름과 실제로 누른 버튼을 따로 기록한다.
- 계정 인증, 메시지 전송, 설정 저장, 실제 예약과 결제를 실행하지 않는다.
