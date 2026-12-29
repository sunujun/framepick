# 모바일 내비게이션 검증 조건

기존 Framepick 탐색 평가에 없던 공개 저장소 12개에서 수정 커밋과 바로 앞의 단일 부모 커밋을 한 쌍씩 선택했다. 각 쌍에서 같은 목표와 같은 브라우저 조작으로 수정 전 결함과 수정 후 정상 동작을 확인한다.

| 프로젝트 | 수정 전 | 수정 후 | 로컬 포트 | 검사 목표 |
| --- | --- | --- | --- | --- |
| [NameTune](https://github.com/ismayilsultanli/nametune.com) | [2984bd7](https://github.com/ismayilsultanli/nametune.com/tree/2984bd7d84b178b9132dc15c9d61751231bd3940) | [3939669](https://github.com/ismayilsultanli/nametune.com/commit/39396698abf3582389fd2d5b9a4288a99bf19381) | 5430 · 5431 | 메뉴 안의 Categories 링크 표시 |
| [RelationshipScan](https://github.com/grzegorznowosielski-bot/relationshipscan) | [2260ce3](https://github.com/grzegorznowosielski-bot/relationshipscan/tree/2260ce38f19d7df608c64db085a4403b8c19503f) | [fb63921](https://github.com/grzegorznowosielski-bot/relationshipscan/commit/fb63921317e3d9b334359609db35b4db10b650d9) | 5432 · 5433 | 메뉴의 EN 링크에서 Escape로 닫기 |
| [Союз](https://github.com/lopushokbot/arenda-klintsy) | [6e17847](https://github.com/lopushokbot/arenda-klintsy/tree/6e17847c9ccb9f19b69a9f2c80cd1326e099fcd3) | [9de4598](https://github.com/lopushokbot/arenda-klintsy/commit/9de459810a302f137e0a278238792a5203759772) | 5434 · 5435 | 러시아어 모바일 메뉴를 Escape로 닫기 |
| [Retinal](https://github.com/szethgdgt/szethgdgt.github.io) | [519860a](https://github.com/szethgdgt/szethgdgt.github.io/tree/519860a265c72695767b317428074b53c6c10fc6) | [18cfcb7](https://github.com/szethgdgt/szethgdgt.github.io/commit/18cfcb770e90defaea169817a1f6180f44cfe192) | 5436 · 5437 | 메뉴를 열면 How it works 링크로 포커스 이동 |
| [CustomStrat Advisory](https://github.com/James-Liebel/customstrat-site) | [3d64172](https://github.com/James-Liebel/customstrat-site/tree/3d6417262252beed64b7ff461bce05c3835833b7) | [0bb2ffc](https://github.com/James-Liebel/customstrat-site/commit/0bb2ffce49f52a8685318ef256f406c0aee5fccc) | 5438 · 5439 | About Us에서 닫고 메뉴 버튼으로 포커스 복귀 |
| [Mitten Technology](https://github.com/rneuwi/MittenTechnology) | [6006caf](https://github.com/rneuwi/MittenTechnology/tree/6006cafe32a9562781179c35297a202683483f7c) | [9077037](https://github.com/rneuwi/MittenTechnology/commit/9077037db23ed239448cfbfbc58724c26e5f038d) | 5440 · 5441 | Services에서 메뉴 닫기와 포커스 복귀 |
| [CoffeeScript Café](https://github.com/jjmginon/coffeescript-cafe-website) | [253ab24](https://github.com/jjmginon/coffeescript-cafe-website/tree/253ab2459389219571a75ec8a99969b610282cef) | [3db1740](https://github.com/jjmginon/coffeescript-cafe-website/commit/3db1740ef3ffac5108a40ea3e222ce6f8ff7ae24) | 5442 · 5443 | 메뉴의 About 링크에서 Escape로 닫기 |
| [Scrollless](https://github.com/OurayGit/scrollless-website) | [b94c30d](https://github.com/OurayGit/scrollless-website/tree/b94c30d7c5cb03fbba96e4241f9e877d7a7e4ac1) | [1f80a61](https://github.com/OurayGit/scrollless-website/commit/1f80a614bbb56d2648b4400011cccce9824edc8c) | 5444 · 5445 | 모바일 메뉴에 Why Scrollless 링크 표시 |
| [Wrad Labs](https://github.com/Wrad-Labs/website) | [88dee3a](https://github.com/Wrad-Labs/website/tree/88dee3a0848728ad6bdd27da7ae0d332d93f6c7f) | [ecd76de](https://github.com/Wrad-Labs/website/commit/ecd76de36f7d94414dc11a0215dafb149fe728f5) | 5446 · 5447 | Home에서 메뉴 닫기와 포커스 복귀 |
| [Lunlalin](https://github.com/Octx29/Lunlalin) | [46f1a4c](https://github.com/Octx29/Lunlalin/tree/46f1a4cd3a5cb2d833741c281228d7bdb4a17f92) | [bc041c0](https://github.com/Octx29/Lunlalin/commit/bc041c0559cca742a647735d7cd9ecf94954deb2) | 5448 · 5449 | 첫 항목에서 메뉴를 닫고 열기 버튼으로 복귀 |
| [Ankur Soni](https://github.com/soniAnkur/ankursoni-portfolio) | [72c6a82](https://github.com/soniAnkur/ankursoni-portfolio/tree/72c6a828fe532ab2231a51d803a9491f9eeb0244) | [0ef81de](https://github.com/soniAnkur/ankursoni-portfolio/commit/0ef81de0325c736bd68a02d6e4243205bfab9b77) | 5450 · 5451 | 모바일 메뉴 안의 Projects 링크 표시 |
| [Chosen Cuts](https://github.com/gcolegonzales/redesign-chosen-cuts) | [12cd4f9](https://github.com/gcolegonzales/redesign-chosen-cuts/tree/12cd4f9a50d9c28eb89288118da9561928f3a6ca) | [11b3a0f](https://github.com/gcolegonzales/redesign-chosen-cuts/commit/11b3a0f4f45a3379c07e5f63d57d83733220ad2d) | 5452 · 5453 | 메뉴 버튼을 눌러 연 뒤 Escape로 닫기 |

## 무엇을 확인하나요?

- **메뉴 안의 링크 표시 3건**. NameTune, Scrollless, Ankur Soni에서 버튼을 누른 뒤 지정한 링크가 메뉴 안에 보여야 한다. 배경이나 푸터의 같은 이름 링크는 제외한다.
- **첫 링크로 포커스 이동 1건**. Retinal은 메뉴가 열리자마자 첫 번째 링크인 01 How it works에 포커스가 있어야 한다.
- **메뉴 닫기 8건**. 모두 첫 클릭으로 메뉴가 실제로 열린 것을 확인한 뒤 Escape로 닫는다. 이 중 6건은 Tab으로 메뉴 안의 링크에 도달하는지 확인한다. 4건은 닫힌 뒤 처음 눌렀던 버튼으로 포커스가 돌아와야 한다.

390 × 844 Chromium 화면에서 원본을 실행하고 DOM의 소속 영역, 표시 상태, 화면 경계, 가운데 지점의 가려짐과 포커스를 검사한다. 준비된 조작이 불가능하거나 실행 오류가 발생한 후보는 포함하지 않았다. 기준 검사에서 쓰는 선택자와 판정 함수는 탐색용 입력에서 제외한다.

공개 GitHub 커밋 검색 결과에서 7개를 새로 찾고, 지난 검색에서 후보 정보만 수집했던 저장소 5개를 추가했다. 과거 평가와 저장소 및 커밋이 겹치지 않는지 점검했다. 기반 모델의 사전 학습 데이터에 포함됐는지는 알 수 없다. 모든 파일은 원본 압축 파일의 정적 자산에서 가져왔고 스크립트나 스타일을 변경하지 않았다. 외부 요청을 차단하므로 일부 이미지와 웹 폰트는 배포 환경과 다르게 표시될 수 있다. 휴대폰 실기기와 백엔드 서비스는 검증 범위에 포함하지 않았다.
## 재현 방법

Python 3.10 이상과 Framepick의 Playwright 및 Chromium이 필요하다. 저장소 루트에서 실행한다.

```sh
(cd evaluation/discovery_cases/ao && shasum -a 256 -c SHA256SUMS)
python3 evaluation/discovery_cases/ao/demo.py prepare
python3 evaluation/discovery_cases/ao/demo.py check
python3 evaluation/discovery_cases/ao/demo.py serve
```

첫 준비 시 누락된 원본은 GitHub에서 내려받는다. 각 스냅샷의 상대 경로와 파일 내용을 SHA-256으로 검증하며 기존 파일과 검증값이 다르면 중단한다. 로컬 파일은 `artifacts/intent/ao/pinned/`에 보관한다. 서버는 127.0.0.1 주소에서만 요청을 받는다.

다른 터미널에서 다음 검사를 실행한다. 사례별로 별도의 브라우저 세션을 만들고 외부 요청을 차단한다. 두 번 모두 조작 경로와 판정 근거가 `preflight.json`과 일치해야 한다.

```sh
node evaluation/discovery_cases/ao/preflight.mjs
node evaluation/discovery_cases/ao/preflight.mjs
```
