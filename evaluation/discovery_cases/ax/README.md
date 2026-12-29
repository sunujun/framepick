# 그룹 ax · 화면에서 확인할 수 있는 기능 결함 11건

각 저장소의 실제 수정 커밋과 그 직전 단일 부모를 별도 로컬 포트에서 실행한다. 원본 HTML, CSS, JavaScript, JSON 중 검사하는 기능에 필요한 파일을 사용한다. 동일한 경로, 1280×800 화면, 조작 순서와 목표로 양쪽을 검증했다.

| 프로젝트 | 수정 전 | 수정 후 | 확인한 동작 |
| --- | --- | --- | --- |
| [Lern-Cockpit](https://github.com/Mimo659/aca_dahsboard) | [ebd31da](https://github.com/Mimo659/aca_dahsboard/tree/ebd31da353ba449a845e79c27f1c331b52382448) | [adcb402](https://github.com/Mimo659/aca_dahsboard/commit/adcb402835da4efdd19a7e2ac809fa8bf6c0c355) | 학습 데이터 로드 후 첫 두 모듈 제목 표시 |
| [What Should I Eat](https://github.com/wendeshiro/What-Should-I-Eat) | [7bce6a5](https://github.com/wendeshiro/What-Should-I-Eat/tree/7bce6a509ad2e9d7c9f4c2923ef4b04934797e88) | [b51d870](https://github.com/wendeshiro/What-Should-I-Eat/commit/b51d870058e97e1c7f035761c2292a25ae0f7255) | 아침 메뉴에서 짭짤한 음식 목록 표시 |
| [Tennis Club Pazardzhik](https://github.com/IliyanBogdanov/tennis-club-pazardzhik) | [3dd2415](https://github.com/IliyanBogdanov/tennis-club-pazardzhik/tree/3dd241584fc24902524f6de33bef84263000efa5) | [367219a](https://github.com/IliyanBogdanov/tennis-club-pazardzhik/commit/367219aeaf5e37d8572e60ec76cb3696cf22155c) | 영어 번역 로드 후 제목과 탐색 메뉴 변경 |
| [Horaires des piscines](https://github.com/ict4ngo/plateaux-sportifs-qc) | [b13bebb](https://github.com/ict4ngo/plateaux-sportifs-qc/tree/b13bebb9360945a6e190f018d2f2f82428e07286) | [0019f04](https://github.com/ict4ngo/plateaux-sportifs-qc/commit/0019f044d54fa6633699bca6022a8dc87485b935) | 월요일 수영장 이용 시간 표시 |
| [Hạt Vàng Café](https://github.com/Namne28/cafe-project) | [1f014f8](https://github.com/Namne28/cafe-project/tree/1f014f8c80ea914ebe2160a207fb617c913ce8db) | [9ead7dd](https://github.com/Namne28/cafe-project/commit/9ead7dd8c50550b3bca7b15a00bb2c955753fb8d) | 메뉴 로드 후 따뜻한 음료 카드 표시 |
| [Aither](https://github.com/rolandnsharp/aither) | [9b99bea](https://github.com/rolandnsharp/aither/tree/9b99bea527eee78e41265c00f91d2f402bba44bb) | [f6c6962](https://github.com/rolandnsharp/aither/commit/f6c6962b5a6b8d0f2a2e2a4050cb95bff71794c3) | 예제 목록과 기본 편집기 내용 불러오기 |
| [Pending Tracker](https://github.com/luuducthang2027-bit/pendingNatcom) | [6a357d5](https://github.com/luuducthang2027-bit/pendingNatcom/tree/6a357d560e6d0cfed87e17a2ac5b5b744cd96bb4) | [77ebeac](https://github.com/luuducthang2027-bit/pendingNatcom/commit/77ebeac691fb6775f7392baaab32000f88c3ab4e) | 로딩 문구가 사라진 뒤 로그인 화면 표시 |
| [Core Venture Properties](https://github.com/Bunshin-Development-Studios/CoreVentureProperties) | [93a6fb3](https://github.com/Bunshin-Development-Studios/CoreVentureProperties/tree/93a6fb3da79adc7a9f83072aeabb2b2a070e0278) | [31426c1](https://github.com/Bunshin-Development-Studios/CoreVentureProperties/commit/31426c19c123cd5dedb79025db8178cccfd6898d) | 빈 제안 요청 폼에서 이름 입력란으로 포커스 이동 |
| [LaunchFolio](https://github.com/jatinpatware/launchfolio) | [fdebf06](https://github.com/jatinpatware/launchfolio/tree/fdebf0683cbd6bc06766cf5c7b825ee64ec57132) | [0a43b73](https://github.com/jatinpatware/launchfolio/commit/0a43b7352ac06f1c4b27648c3b7e2f7822cd44d0) | 직무명을 지운 뒤 포트폴리오 생성 버튼 비활성화 |
| [Odin Tic Tac Toe](https://github.com/hussein-m-kandil/top-javascript-study) | [3e3576b](https://github.com/hussein-m-kandil/top-javascript-study/tree/3e3576b6489d845d358cbff0e091f33374849209) | [43343ed](https://github.com/hussein-m-kandil/top-javascript-study/commit/43343ed1b61935b4bff203c6d096189e250fdb05) | 빈 보드에서 두 명 모드를 초기화하고 인원 선택 다시 표시 |
| [Stopwatch](https://github.com/rajputshashank003/Stopwatch-0.0.01) | [3bdf601](https://github.com/rajputshashank003/Stopwatch-0.0.01/tree/3bdf6014ab65ac0bf33ef7e7005becc15a35e5dc) | [33d0429](https://github.com/rajputshashank003/Stopwatch-0.0.01/commit/33d0429dfbf48bfce0ce13af6584b4759864c08e) | 작동 중 초기화 후 숫자와 재시작 버튼 확인 |

## 재현

Framepick 루트에서 실행한다. [파일 목록과 SHA-256](snapshots.json)에 각 버전의 저장소 숫자 ID, 커밋과 로컬 배치 경로가 있다. 서버는 127.0.0.1의 5760–5781 포트를 사용한다.

```sh
python3 evaluation/discovery_cases/ax/demo.py prepare
python3 evaluation/discovery_cases/ax/demo.py check
python3 evaluation/discovery_cases/ax/demo.py serve
```

다른 터미널에서 동일한 Playwright 검사를 두 번 실행한다. [기준 기록](preflight.json)과 조작 이력, 화면 판정이 일치해야 한다.

```sh
node evaluation/discovery_cases/ax/preflight.mjs
node evaluation/discovery_cases/ax/preflight.mjs
```

## 검증 범위

- 비동기 로드 7건 중 6건은 GitHub Pages 하위 경로에서 데이터 요청이 완료됐을 때 표시되는 실제 항목을 확인한다. [기준 판정기](oracle.mjs)는 지정한 목록·메뉴·표·편집기를 확인하고 관련 리소스 요청의 HTTP 200 응답과 대조한다. 관찰 결과가 엇갈리면 평가를 중단한다. 나머지 1건은 앱이 시작되면서 로딩 문구가 사라지고 로그인 폼이 표시되는지 확인한다.
- 폼 2건은 빈 필드의 포커스와 생성 버튼의 비활성화를 검증한다. 입력 데이터에는 임의의 이름과 직무만 사용한다. 빈 폼에서 외부 전송을 시도하는 요청은 브라우저에서 차단한다.
- 상태 변경 2건은 빈 보드에서 인원 설정과 선택창이 초기화되는지, 스톱워치의 모든 숫자와 재시작 버튼이 함께 초기화되는지 확인한다.
- 매 실행마다 빈 Chromium 컨텍스트를 사용한다. 동일한 로컬 출처의 읽기 요청만 허용한다. 실제 인증·전송이나 외부 데이터 갱신, 미디어 재생과 장식 이미지는 평가 범위에서 제외한다. 테스트 중 DOM, 네트워크 응답이나 앱 타이머를 바꾸지 않는다.
- 이전 Framepick 평가 이력에서 중복을 제외했다. 공개 저장소가 기반 모델 학습에 쓰였는지는 확인할 수 없다. 선택한 기능에서 수정 전후 차이를 재현한 표본이므로 전체 웹의 결함 발생률을 추정할 수 없다.
