# 그룹 aq · 폼 입력과 검증

이전 UI 탐색 평가에 쓰지 않은 공개 프로젝트 10개에서 폼 입력 관련 수정 커밋과 그 커밋의 유일한 직전 부모를 골랐습니다. GitHub의 커밋 정보로 부모 관계를 확인하고, 파일 144개를 커밋별 원본과 바이트 단위로 대조했습니다. 각 프로젝트의 두 버전에 같은 1280×800 화면 크기와 시작 위치, 입력값, 조작, 검증 조건을 적용했습니다.

| 프로젝트 | 수정 전 | 수정 후 | 확인한 동작 |
| --- | --- | --- | --- |
| [Pelvic-One](https://github.com/ms-9-5/Pelvic-One-Website) | [9e2156f](https://github.com/ms-9-5/Pelvic-One-Website/tree/9e2156faadeeeea731c6faac1baa1b7e81a0c86d) | [1c3e04a](https://github.com/ms-9-5/Pelvic-One-Website/commit/1c3e04af5bdb2926a44c4a21512094213fb69476) | 잘못된 이메일로 문의 시 성공 안내 차단 |
| [Kipu](https://github.com/PircaIndustries/Landing-Page-Kipu) | [27f1504](https://github.com/PircaIndustries/Landing-Page-Kipu/tree/27f1504671de414ea7c27f2a921b48ec287db00c) | [a306ca0](https://github.com/PircaIndustries/Landing-Page-Kipu/commit/a306ca03d96803d42341502b924f95c8af389e67) | 문의 내용을 지운 뒤 필수 입력 검증 |
| [Thomas Grist](https://github.com/thomasgrist/tgswebsite2025) | [100e91b](https://github.com/thomasgrist/tgswebsite2025/tree/100e91b128d47c5e04f94000753eb97719810115) | [c6d8b68](https://github.com/thomasgrist/tgswebsite2025/commit/c6d8b68c8ef39e11cf8d40a1c298e4aa1c546960) | 빈 피드백 제출 시 메시지 아래 오류 표시 |
| [Not On Mondays](https://github.com/messagetotheman-beep/notonmondays-site) | [bcdb698](https://github.com/messagetotheman-beep/notonmondays-site/tree/bcdb6985d8504769825975ac41d6fd0e8a2c36a5) | [fabee6e](https://github.com/messagetotheman-beep/notonmondays-site/commit/fabee6eb634e30c0d3d7ab7327250176591fcff2) | 선택을 취소한 서비스 항목의 필수값 확인 |
| [CHEKO](https://github.com/abc-s/201-final-project) | [a000e28](https://github.com/abc-s/201-final-project/tree/a000e2855e2c834e12ab3e0f5a35f68006eb1453) | [80bc909](https://github.com/abc-s/201-final-project/commit/80bc9091e34150a03b9e2c6268503518bfc14b06) | 제목을 지운 상태로 새 목록 추가 차단 |
| [Lot’N’Go](https://github.com/LotNGo-Engineering/LotNGo-Marketing) | [3d05a5c](https://github.com/LotNGo-Engineering/LotNGo-Marketing/tree/3d05a5c8f532d119f42b5ed798f2a687d22e0bd1) | [45e2418](https://github.com/LotNGo-Engineering/LotNGo-Marketing/commit/45e241823d24eac64bc799c49a084b015bdc1059) | 대기 명단의 잘못된 전화번호에 오류 테두리 표시 |
| [MySenFinance](https://github.com/xgeovanedamasceno/frontend-javascript-crud) | [cfb7bc4](https://github.com/xgeovanedamasceno/frontend-javascript-crud/tree/cfb7bc4fd6cdb78ae98f03b9824c8b6e6a4039d0) | [0bc221f](https://github.com/xgeovanedamasceno/frontend-javascript-crud/commit/0bc221f02d5b5fc2d3b2c8f680061c8cc3921304) | 수입 분류를 빠뜨린 거래의 저장 차단과 값 유지 |
| [DoryAngel](https://github.com/dror75p-ops/Doryangel-web-3-carousel-blog) | [ba7e696](https://github.com/dror75p-ops/Doryangel-web-3-carousel-blog/tree/ba7e696e2378fa134f43df33f2692b01782b291a) | [450432a](https://github.com/dror75p-ops/Doryangel-web-3-carousel-blog/commit/450432aff7b88d44a5f9e26aa2ed4dc130660233) | 문자·전화 수신 미동의 상태에서 문의 폼 유효성 확인 |
| [Tohfet Al Benaa](https://github.com/darkenwasnttaken-stack/Tohfetalbenaa.ae) | [2a9ec86](https://github.com/darkenwasnttaken-stack/Tohfetalbenaa.ae/tree/2a9ec86b281eb52d7c2ca015dc331d00ff7b4a73) | [24342b6](https://github.com/darkenwasnttaken-stack/Tohfetalbenaa.ae/commit/24342b6daa9e589dc87975e1e4e36517a24f54c8) | 짧은 공사 설명을 입력한 뒤 오류 안내 확인 |
| [Generador de Sopes de Lletres](https://github.com/epuig83/word-search) | [9f7be1e](https://github.com/epuig83/word-search/tree/9f7be1ed2c87dde477dcb4becd7914e352f4ce02) | [290a7d6](https://github.com/epuig83/word-search/commit/290a7d699b1a706be66a997ef66aa442876206e2) | 공백만 있는 주제로 낱말 찾기 활동 생성 차단 |

## 검증 범위

- [검사 목표와 독립 재현 경로](cases.json)는 실제 입력, 내용 지우기, 선택과 취소, Tab으로 이동, 버튼 클릭을 조합합니다. 테스트용 값만 사용하며 인터넷을 통한 폼 제출, 결제, 계정 생성은 수행하지 않습니다.
- [독립 판정](oracle.mjs)은 실제 브라우저에서 입력란의 유효성, 오류 안내와 성공 메시지의 노출, 포커스, 저장 후 화면과 입력값을 확인합니다. Kipu와 Not On Mondays는 선택이나 입력을 취소한 뒤 누락 상태를, DoryAngel은 선택 사항인 수신 동의를 생략한 폼의 유효성을 제출 전에 확인합니다. 프로젝트별 판정 함수와 정답은 제품의 탐색 입력에서 제외합니다.
- [사전 검증 결과](preflight.json)는 결함이 존재하는지와 같은 동작이 수정 후 정상인지 구분하는 기준 자료입니다. 자동 탐색기가 직접 이 문제를 찾았다는 뜻은 아닙니다.
- 각 커밋에서 필요한 HTML, CSS, JavaScript와 일부 로컬 리소스만 가져옵니다. 외부 서비스, 백엔드 수신 여부, 누락된 이미지와 웹폰트의 시각 품질은 평가하지 않습니다.

## 재현 방법

Framepick 루트에서 실행하세요. `prepare`는 [스냅숏 목록](snapshots.json)에 지정된 원본을 `artifacts/generalization/aq/sites`로 가져옵니다. 기존 복사본의 내용이 SHA-256과 일치하지 않으면 중단합니다.

```sh
python3 evaluation/discovery_cases/aq/demo.py prepare
python3 evaluation/discovery_cases/aq/demo.py check
python3 evaluation/discovery_cases/aq/demo.py serve
```

서버는 127.0.0.1의 5500–5519 포트에만 바인딩합니다. 다른 터미널에서 Playwright와 Chromium으로 두 버전을 재현합니다. 독립 검사는 격리된 브라우저 세션으로 외부 요청과 POST를 차단합니다.

```sh
node evaluation/discovery_cases/aq/preflight.mjs
```

기록한 조작 순서나 판정 근거가 달라지면 검사가 실패합니다. 서버는 실행한 터미널에서 Ctrl+C로 종료할 수 있습니다.
