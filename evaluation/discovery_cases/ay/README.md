# 그룹 ay · 입력 검증과 사용자가 바꾼 데이터

공개 저장소 11곳에서 입력 검증 8건과 데이터 변경 3건을 선정했습니다. GitHub API에서 각 수정 커밋의 부모가 하나임을 확인하고 해당 부모를 수정 전 버전으로 지정했습니다. 두 버전에서 사용한 정적 파일 총 73개를 원본 커밋에서 다시 받아 바이트 단위로 대조했습니다.

| 프로젝트 | 수정 전 | 수정 후 | 검사 내용 |
| --- | --- | --- | --- |
| [Kasalo](https://github.com/zeiky111/kasalo) | [483f952](https://github.com/zeiky111/kasalo/tree/483f952353c96b48199871d4c9f5050a9c51f743) | [1b463d7](https://github.com/zeiky111/kasalo/commit/1b463d719f2fdabf1305a26c62a20a7b09ab413d) | 두 글자 이름의 잘못된 경고 |
| [Manay](https://github.com/simonCatBot/manay-website) | [c1ffa13](https://github.com/simonCatBot/manay-website/tree/c1ffa13f24c1d3f9d555423e34bde4373963a99e) | [dc1dc7a](https://github.com/simonCatBot/manay-website/commit/dc1dc7ab90e32dd8f2f50c393fc6567a9dd54afb) | 잘못된 이메일을 입력한 항목 옆에 안내 |
| [RPM Global Exports](https://github.com/rpmglobalexports-debug/rmpglobalexports) | [3589727](https://github.com/rpmglobalexports-debug/rmpglobalexports/tree/3589727c44baf8a3e7194722cd8ee942f7ebf7f3) | [b535fa9](https://github.com/rpmglobalexports-debug/rmpglobalexports/commit/b535fa9e8ce22e4ccf6951a07a6879de000c35b6) | 견적 요청에서 회사명과 국가 필수 입력 |
| [Firnas Technologies](https://github.com/enesbakkar/firnas_v2) | [3aba132](https://github.com/enesbakkar/firnas_v2/tree/3aba132bf19d5a3d7a380888a7a2f9dfe5dd60f7) | [710f303](https://github.com/enesbakkar/firnas_v2/commit/710f30320d9582330b53552a6173da4fcded2d90) | 소속을 비워 둔 개인 문의 |
| [Josmiancare](https://github.com/kayexpert/Josmiancare) | [b62480b](https://github.com/kayexpert/Josmiancare/tree/b62480bacc826975875565b2ab546d6563dada79) | [121ef7f](https://github.com/kayexpert/Josmiancare/commit/121ef7f8b6ba65c30ac36abe63005dfe9b2ca314) | 문의 양식에서 수집 동의를 취소했을 때의 유효성 |
| [Muntin Digital](https://github.com/Donwonmagic/potentially-profitable) | [1270122](https://github.com/Donwonmagic/potentially-profitable/tree/12701225dfc6924260ee02298e7717132ad6abd4) | [8da9ff6](https://github.com/Donwonmagic/potentially-profitable/commit/8da9ff62c9b24007535e64da3f5ce073b610e051) | 상담 분야 미선택 시 항목 옆의 오류 안내 |
| [Levent Marine Tech](https://github.com/leventepostaabd/leventmarinetech-site) | [e3ccb9f](https://github.com/leventepostaabd/leventmarinetech-site/tree/e3ccb9f50d48b6a4f7059727665607f125f5ce7e) | [a226349](https://github.com/leventepostaabd/leventmarinetech-site/commit/a2263498d24d3bc5572f41a51748dec96cf34268) | 도메인 확장자가 없는 이메일 형식 검증 |
| [Classic Car Shop](https://github.com/Pouria728/classic-car-shop) | [65d3388](https://github.com/Pouria728/classic-car-shop/tree/65d3388382211c08c0ac5afd51fc9598a9ff9121) | [0a4f83e](https://github.com/Pouria728/classic-car-shop/commit/0a4f83e2167b84691746adce54e6cdac9e88cd24) | 신규 차량의 음수 가격 제한 |
| [食客 Food Delivery](https://github.com/Seawhy-ai/food-delivery) | [2b5ae3d](https://github.com/Seawhy-ai/food-delivery/tree/2b5ae3d9c62aa0cc47f29c8de0f01aa05752a541) | [e16febf](https://github.com/Seawhy-ai/food-delivery/commit/e16febfe8fe70100a6c8d3814e3d24ac7538897d) | 테마 전환과 브라우저 설정 저장 |
| [JS Apps Todo](https://github.com/fadyehabamer/js-apps) | [7044a1a](https://github.com/fadyehabamer/js-apps/tree/7044a1a589e5f65455e7ff02b9685b31c756147c) | [1d1a2ba](https://github.com/fadyehabamer/js-apps/commit/1d1a2ba533bc3ace547f03bbb52a1c15fb3437b4) | 공백으로 된 할 일 등록 방지 |
| [Jessica Rojas](https://github.com/jessicarojas1/jessicarojas1.github.io) | [19eeaa2](https://github.com/jessicarojas1/jessicarojas1.github.io/tree/19eeaa23b3cb5c464a42ffb0e67560c494221f1c) | [7953327](https://github.com/jessicarojas1/jessicarojas1.github.io/commit/79533274b6495ade69ffdcc3fd74d69693966bd1) | 내용이 공백뿐인 문의의 저장 차단 |

## 동작과 판정 기준

[검사 목표와 조작 순서](cases.json)에 따라 Chromium의 새 브라우저 컨텍스트에서 1280×800 화면으로 실행합니다. 수정 전후 각각 같은 시작 경로와 입력값, 키 입력, 클릭 순서를 사용합니다. [독립 판정 코드](oracle.mjs)로 두 버전의 결과를 확인합니다. [사전 검증 기록](preflight.json)은 수정 전 실패와 수정 후 통과를 재현한 기록입니다. 자동 탐색 제품의 예측과 별도로 관리합니다.

- 입력 항목의 필수 여부와 오류 표시를 구분합니다. 예를 들어 Manay는 이메일 옆에 남는 안내 문구, Levent Marine은 도메인 확장자가 빠진 이메일에 표시하는 오류와 포커스를 확인합니다.
- 食客에서는 달 버튼을 누른 후 화면의 테마와 브라우저에 저장된 설정이 함께 바뀌는지 확인합니다. JS Apps Todo에서는 할 일 한 건을 추가한 뒤 공백만으로 새 항목을 추가해 목록과 개수를 함께 확인합니다. Jessica Rojas에서는 공백으로만 된 문의가 브라우저의 제출 기록에 저장되는지 확인합니다.
- 모든 브라우저 요청은 해당 로컬 주소로 제한하고 POST 등 쓰기 요청을 차단합니다. 이메일 발송과 서버 처리, 장식 이미지 및 외부 라이브러리는 평가에서 제외합니다. Levent Marine의 외부 메시지 창과 API 요청은 모두 차단하며 페이지 안의 입력 검증만 확인합니다. JS Apps Todo에서는 공백 검사 후 호출하는 외부 알림창이 실행되지 않아도 목록에 빈 항목을 추가하는 분기는 실행되지 않습니다.

## 로컬 재현

Framepick 루트에서 실행하세요. `prepare`는 [스냅숏 목록](snapshots.json)에 고정한 정적 파일을 `artifacts/plancheck/ay/sites`에 가져옵니다. 이미 보유한 파일은 덮어쓰지 않습니다. SHA-256이 다르면 중단합니다.

```sh
python3 evaluation/discovery_cases/ay/demo.py prepare
python3 evaluation/discovery_cases/ay/demo.py check
python3 evaluation/discovery_cases/ay/demo.py serve
```

서버가 127.0.0.1의 5800–5821 포트에서 실행되는 동안 다른 터미널에서 다음 명령으로 두 버전의 재현 기록을 확인합니다.

```sh
node evaluation/discovery_cases/ay/preflight.mjs
```
