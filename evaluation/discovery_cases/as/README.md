# 그룹 as · 사용자의 조작에 따라 달라지는 숫자와 결과

공개 저장소 9곳에서 유지보수자가 UI 동작을 고친 커밋과 단일 부모 커밋을 가져왔다. 각 쌍의 화면 크기, 목적, 클릭 대상과 입력값, 조작 순서는 같다. 원본 HTML·CSS·JavaScript와 필요한 정적 자산을 사용하며, 별도의 결함이나 동작을 삽입하지 않는다. 아래 링크에서 패치와 직전 버전을 확인할 수 있다.

| 프로젝트 | 수정 전 | 수정 후 | 확인한 동작 |
| --- | --- | --- | --- |
| [Basic Calculator](https://github.com/billyx86/javascript-calculator) | [c066a4d](https://github.com/billyx86/javascript-calculator/tree/c066a4de7e1e97df7e0f2065050d871bbbcd9ce3) | [c6f6e90](https://github.com/billyx86/javascript-calculator/commit/c6f6e904d8573091c8e23b1037ca74fe1c267426) | 입력한 숫자의 부호 변경 |
| [Simulador Fundo Pensões](https://github.com/mjfabricacaetanoauto-stack/simulador-pensoes) | [31f1d2b](https://github.com/mjfabricacaetanoauto-stack/simulador-pensoes/tree/31f1d2b5f9b93150aa714a79a4a2f16300cae050) | [f9af613](https://github.com/mjfabricacaetanoauto-stack/simulador-pensoes/commit/f9af6138450374f017ae5668d12311511dec14df) | 모의 월급으로 월별·연간 합계 계산 |
| [Web Calculator](https://github.com/M1llsie/M1llsie-summative-repository) | [06c07e9](https://github.com/M1llsie/M1llsie-summative-repository/tree/06c07e9d4cb56c0bd88a9920141e588917f5c0dd) | [b58b7d4](https://github.com/M1llsie/M1llsie-summative-repository/commit/b58b7d4949a9d87e864938b24425cddf90421ae1) | 버튼의 숫자와 표시 값 일치 |
| [Tip Calculator](https://github.com/Napier40/calculators) | [e1862fc](https://github.com/Napier40/calculators/tree/e1862fccac8ebb480727e45c7bcb8a535a3f305f) | [8aa4472](https://github.com/Napier40/calculators/commit/8aa4472eed177d91d24ede12c684818d59cbd1a0) | 팁을 포함한 총액과 인당 금액 계산 |
| [Gift Haven](https://github.com/harshini16906/E-Commerece) | [c5cfeb3](https://github.com/harshini16906/E-Commerece/tree/c5cfeb3832db0bb0fcaaead44c5555af31f6d460) | [cffe102](https://github.com/harshini16906/E-Commerece/commit/cffe102c2b4d3b2f8337527e0da0704704edc5fb) | 상품 한 개 추가 후 장바구니 수량 표시 |
| [Jbaz’s Calculator](https://github.com/Julian-Bazo/odin-calculator) | [0941a59](https://github.com/Julian-Bazo/odin-calculator/tree/0941a593de1418dd0949909b1ebd437088cd5b54) | [4cce23f](https://github.com/Julian-Bazo/odin-calculator/commit/4cce23f957919e2489dce28eb3b6942dbf1a138d) | 계산을 마친 뒤 새 숫자 입력 |
| [Simple Calculator](https://github.com/avik-ch/simple-calculator) | [fdb0e17](https://github.com/avik-ch/simple-calculator/tree/fdb0e1715f6e883127cecff4d9a39b1628fd70f7) | [cf4bcb3](https://github.com/avik-ch/simple-calculator/commit/cf4bcb3d7368d92bb91104776db65653161f3f0b) | 마지막 숫자 삭제 후 0 표시 |
| [Rafa Calculator](https://github.com/rafa1510/calculator) | [90528a6](https://github.com/rafa1510/calculator/tree/90528a6d53db88ada0b93092c73c2a87a3537ed4) | [93f4539](https://github.com/rafa1510/calculator/commit/93f45392556e998304ea36f25278a2c1255560e3) | 덧셈 연산자를 두 번 누른 뒤 피연산자 유지 |
| [Project Calculator](https://github.com/jlcarg/project-calculator) | [2a3abac](https://github.com/jlcarg/project-calculator/tree/2a3abac572a1f6d1fa13bacd47026893b62fe713) | [68af470](https://github.com/jlcarg/project-calculator/commit/68af47046277cf9d2af1dcb82ffcd1e963497dda) | 연산자 입력 직후 첫 번째 숫자 유지 |

## 독립 재현

Framepick 루트에서 실행한다. [스냅숏 목록](snapshots.json)에 기록된 파일만 가져오고 디렉터리별 SHA-256을 비교한다. 서버는 127.0.0.1의 5560–5577 포트에서만 실행한다.

```sh
python3 evaluation/discovery_cases/as/demo.py prepare
python3 evaluation/discovery_cases/as/demo.py check
python3 evaluation/discovery_cases/as/demo.py serve
```

다른 터미널에서 Playwright와 Chromium으로 독립 검사를 실행한다. 18개 버전의 조작 이력과 최종 판정을 [기준 결과](preflight.json)와 대조한다.

```sh
node evaluation/discovery_cases/as/preflight.mjs
node evaluation/discovery_cases/as/preflight.mjs
```

## 검증 기준과 범위

- [기준 판정기](oracle.mjs)는 각 작업의 마지막 조작을 마친 뒤 지정한 결과 영역에 실제로 표시된 텍스트 또는 입력란의 값을 읽는다. 숫자 버튼 자체와 다른 표시 영역의 같은 값은 인정하지 않는다. 같은 선택자로 여러 요소가 잡히면 검사를 중단한다.
- 단순 계산기 6건, 금액 입력과 결과 계산 2건, 장바구니 수량 1건이다. 산술 입력과 출력 표시에 사례가 집중돼 있어 데이터 편집 전반을 대표하지 않는다. 연산자 반복 입력처럼 제품별 규칙이 다를 수 있는 사례는 해당 수정 커밋에 명시된 동작을 기준으로 삼았다.
- 포르투갈어 시뮬레이터와 팁 계산기는 각각 월·연 합계 두 값과 팁·총액·인당 금액 세 값을 모두 확인한다. 금액은 앱 동작을 검증하기 위한 임의 입력값이다.
- Gift Haven에서는 장바구니 링크에 선택한 상품 수가 표시되는지 확인한다. 주문을 진행하거나 서버의 재고·결제 상태를 검증하지 않는다.
- 각 버전은 새 Chromium 컨텍스트에서 1280×860으로 시작한다. 외부 네트워크 요청, 웹소켓, 서비스 워커를 차단한다. 원격 이미지·폰트는 검증 대상에서 제외한다.
- 선정 단계에서 두 버전의 행동 차이를 확인한 사례만 포함했다. 최초 조사 시점까지 Framepick이 수집한 평가 이력에서 저장소와 커밋이 중복되는지 점검했다. 기반 모델 학습 중 이 코드에 노출된 적이 있는지는 알 수 없다.
