# 그룹 av · 폼 입력과 로컬 데이터 변경

이전 탐색 평가에 사용하지 않은 공개 프로젝트 11개에서 폼 입력 동작 6건과 데이터 변경 동작 5건을 골랐습니다. 각 수정 커밋에 부모가 하나뿐인지 GitHub 커밋 정보로 확인했습니다. 수정 직전과 직후의 정적 원본 파일 86개를 커밋별로 다시 내려받아 바이트 단위로 대조했습니다.

| 프로젝트 | 수정 전 | 수정 후 | 확인한 동작 |
| --- | --- | --- | --- |
| [BY Sirius Group](https://github.com/ozgunustuay-sirius/bysirius.com) | [9541ad3](https://github.com/ozgunustuay-sirius/bysirius.com/tree/9541ad3b0ff6a6e9172cb456944d2590c88f3da1) | [fce3bb5](https://github.com/ozgunustuay-sirius/bysirius.com/commit/fce3bb527470372f14156b6668661983d5bee301) | 무료 분석 신청 시 동의하지 않은 상태의 유효성 확인 |
| [The Cat Cafe Singapore](https://github.com/jeffersonsoh-arch/thecatcafe-sg) | [606b537](https://github.com/jeffersonsoh-arch/thecatcafe-sg/tree/606b53700378df03fffccaa5a809499336206d66) | [fa9e989](https://github.com/jeffersonsoh-arch/thecatcafe-sg/commit/fa9e989c00ddfff6a7a0da7823181691d623c997) | 선물 받는 사람의 이메일을 지우면 선물 전용 입력란 숨김 |
| [VITARA](https://github.com/akbknight/vitara) | [6dd9f3a](https://github.com/akbknight/vitara/tree/6dd9f3a6ef276c8a798a16a45fa54ef1c709ac79) | [f7e17f3](https://github.com/akbknight/vitara/commit/f7e17f3148ccbeba03e6044c1db5b1ba1cb48278) | 잘못된 대기 명단 이메일에 오류 표시와 포커스 복귀 |
| [The Lightsmith](https://github.com/The-Lightsmith/the-lightsmith.github.io) | [7b46245](https://github.com/The-Lightsmith/the-lightsmith.github.io/tree/7b4624595056f984c567e7593394127116abf769) | [50fd7df](https://github.com/The-Lightsmith/the-lightsmith.github.io/commit/50fd7df0e78fade5a6454a091d7a9b4a7eb9e417) | 잘못된 연락처에서 포커스가 떠나면 입력 안내 표시 |
| [Bar Restaurant Ateneu Unió](https://github.com/MallenK/BarRestaurantAteneuUnio) | [ddc277f](https://github.com/MallenK/BarRestaurantAteneuUnio/tree/ddc277f19e4f30d1f20f08c4b5be9bd9a6ab05ab) | [792c893](https://github.com/MallenK/BarRestaurantAteneuUnio/commit/792c8936538df14af5e2560e95d1b3677e1252df) | 예약자 이름과 요청 메시지의 최소 길이 검사 |
| [MD Mowing](https://github.com/mdmowing/MDMowing.net) | [1c94c51](https://github.com/mdmowing/MDMowing.net/tree/1c94c51eca47ef38bf203b37763679e6905571dd) | [cc30255](https://github.com/mdmowing/MDMowing.net/commit/cc302550329e4b2ee76b809ea3ae22e085febcdb) | 견적 요청 주소 입력 뒤 필수 전화번호로 바로 이동 |
| [Reading Challenge](https://github.com/wyldphyre/ReadingChallengeSPA) | [26d57dd](https://github.com/wyldphyre/ReadingChallengeSPA/tree/26d57dd49761949d67fcd8389cbf4ca68e103f9f) | [71bbe25](https://github.com/wyldphyre/ReadingChallengeSPA/commit/71bbe25377fcc7c8fea2fe01adff4310c93102c7) | 잠근 독서 목표의 삭제 버튼 비활성화 |
| [11:11:11](https://github.com/garavindhan2906-dotcom/11-11-11-referal-project) | [3a52429](https://github.com/garavindhan2906-dotcom/11-11-11-referal-project/tree/3a524294389566ca55092e2af720d9bcc0687e60) | [5d34692](https://github.com/garavindhan2906-dotcom/11-11-11-referal-project/commit/5d346924c812aacc73c21a12e9edbef6f98af712) | 상품 상세 페이지 이동 뒤에도 담은 오일 한 개 유지 |
| [World Class Auto Parts](https://github.com/Worldclassautoja/worldclass-autoparts) | [16c23a5](https://github.com/Worldclassautoja/worldclass-autoparts/tree/16c23a5a5073d0cca8752282ece69e911d768c48) | [31f19d1](https://github.com/Worldclassautoja/worldclass-autoparts/commit/31f19d1b279fd5c9b0317f45decf71b19a0e6332) | 같은 부품을 두 번 담은 뒤 장바구니에서 한 줄에 수량 2 표시 |
| [Anchor Nutrition](https://github.com/judahlionshadpour-ops/anchor-v4) | [27514c2](https://github.com/judahlionshadpour-ops/anchor-v4/tree/27514c21de5411ea028dfca34b081895170d017b) | [f04650b](https://github.com/judahlionshadpour-ops/anchor-v4/commit/f04650b7927d5680896cad9937ac8caafb6f502e) | 상품 추가와 동시에 열리는 장바구니에서 품목과 수량 확인 |
| [Hatake TCG](https://github.com/EWilliamHertz/Hatake5) | [dadc4da](https://github.com/EWilliamHertz/Hatake5/tree/dadc4da9da821c132923e7acf452a20f9a1c7ff3) | [e548b6b](https://github.com/EWilliamHertz/Hatake5/commit/e548b6bf8a342b46edbe35439f6d96e57bbd194c) | 상품 사진 확대 없이 관심 목록에 가방 한 개 저장 |

## 검증 방법과 범위

[검사 목표와 재현 순서](cases.json)에 따라 프로젝트마다 1280×800 화면에서 수정 전후로 같은 시작 경로, 입력값, 클릭, 키 조작을 반복합니다. [독립 판정 코드](oracle.mjs)는 각 결과에 동일한 조건을 적용합니다. [재현 기록](preflight.json)에는 조작 순서와 판정 근거가 있습니다. 이 절차로 정한 결함 여부는 이후 자동 탐색 결과와 비교할 기준입니다.

- 무료 분석 신청 폼은 두 버전 모두 업종에서 Gyms를 고릅니다. 그러면 여섯 번의 조작으로 필수 동의 항목을 제외한 입력 요건을 모두 충족할 수 있습니다.
- 폼은 미동의 상태의 브라우저 유효성, 입력을 지울 때 사라져야 하는 조건부 필드, 제출 시점과 포커스 이동 시점의 오류 안내, 최소 글자 수와 필수 입력란을 검사합니다. VITARA의 대기 명단 등록은 원본 페이지가 로컬에서 처리합니다. 1초 후 성공 표시와 오류 안내를 확인합니다.
- 독서 목표는 2035년에 12권을 읽겠다는 목표를 추가한 뒤 잠금 상태와 삭제 버튼의 비활성화를 함께 확인합니다. 실제 삭제는 수행하지 않습니다.
- 쇼핑 사례는 새 브라우저 컨텍스트에서 상품을 추가하고, 다른 페이지로 이동한 뒤에도 같은 항목이 표시되는지, 동일 상품이 한 줄에 올바른 수량으로 합쳐지는지, 장바구니가 열리는지, 관심 목록에 담은 상품이 나타나는지 확인합니다. 11:11:11에서는 인트로를 건너뛰고 뉴스레터 팝업이 뜨기까지 2초를 기다립니다.
- 외부 요청과 POST를 차단하고 테스트용 값만 입력합니다. 주문·결제나 외부 전송은 수행하지 않습니다. 로컬에서 필요한 정적 파일만 사용하므로 누락된 이미지, 폰트, 영상과 외부 서비스 동작은 평가하지 않습니다. Hatake TCG는 두 커밋 모두 참조한 스타일시트 경로에 파일이 없어 목록과 저장된 상품, 사진 보기의 활성 상태를 확인합니다.

## 로컬 재현

Framepick 루트에서 실행하세요. `prepare`는 [스냅숏 목록](snapshots.json)에 고정된 원본을 `artifacts/functional/av/sites`에 가져오며 기존 복사본은 덮어쓰지 않습니다. SHA-256이 다르면 중단합니다.

```sh
python3 evaluation/discovery_cases/av/demo.py prepare
python3 evaluation/discovery_cases/av/demo.py check
python3 evaluation/discovery_cases/av/demo.py serve
```

서버는 127.0.0.1의 5700–5721 포트에서 동작합니다. 다른 터미널에서 아래 명령으로 Chromium과 Playwright를 사용해 재현 기록과 비교합니다.

```sh
node evaluation/discovery_cases/av/preflight.mjs
```
