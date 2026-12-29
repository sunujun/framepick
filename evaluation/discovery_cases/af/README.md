# 모바일 메뉴의 키보드 탐색과 화면 이동

12개 공개 저장소마다 실제 수정 커밋과 바로 앞 부모 커밋에서 같은 작업을 수행한다. 한 저장소에서 하나의 결함만 센다. 수정 전 12건은 결함 사례, 수정 후 12건은 정상 대조다. 실행 환경은 Chromium의 390 × 844 모바일 화면이다.

| 프로젝트 | 수정 전 | 수정 후 | 로컬 포트 | 확인할 동작 |
| --- | --- | --- | --- | --- |
| [Classic Dinner Resort](https://github.com/owilioduor-a11y/A-SIMPLE-WEBPAGE-DESIGN-Classic-Sticky-Toffee-Pudding-Recipe-page-) | [a8290a7](https://github.com/owilioduor-a11y/A-SIMPLE-WEBPAGE-DESIGN-Classic-Sticky-Toffee-Pudding-Recipe-page-/tree/a8290a739106dcd2a4f06adc4788ce0ee8c6fd67) | [9bf0308](https://github.com/owilioduor-a11y/A-SIMPLE-WEBPAGE-DESIGN-Classic-Sticky-Toffee-Pudding-Recipe-page-/commit/9bf0308a697d26c176715bbd24f4ccd6595d6470) | 5130 · 5131 | Tab으로 이동한 뒤 메뉴를 닫고 버튼으로 복귀 |
| [Digital Resume](https://github.com/Mohit-robo/Digital-Resume) | [cc27d94](https://github.com/Mohit-robo/Digital-Resume/tree/cc27d94b39858f4fd6e4c8ea6179c4ddfb57abb9) | [71fe58e](https://github.com/Mohit-robo/Digital-Resume/commit/71fe58e8cdfc907f26a9c44051643d1eab76d915) | 5132 · 5133 | Tab 두 번으로 메뉴 링크로 이동한 뒤 Escape로 닫고 복귀 |
| [ACR Engineering](https://github.com/ACR-Engineering/Personal-Website) | [b293bb0](https://github.com/ACR-Engineering/Personal-Website/tree/b293bb08b8553d855196d77dc08ad887a8cee4f2) | [c906c69](https://github.com/ACR-Engineering/Personal-Website/commit/c906c692125da6c391c667a118f48aff74c15497) | 5134 · 5135 | 모바일 메뉴를 닫고 열기 버튼에 포커스 유지 |
| [Elia Baisch](https://github.com/BaischElia/BaischElia.github.io) | [3d5ea9b](https://github.com/BaischElia/BaischElia.github.io/tree/3d5ea9b798ec2bc9efea728c395a1d1f3d6a9ad7) | [81a860c](https://github.com/BaischElia/BaischElia.github.io/commit/81a860c5ce0bd20cdfaf3061a3d479a5fca7b104) | 5136 · 5137 | 전체 화면 탐색 메뉴 닫기 |
| [UCAS Engineering](https://github.com/UCAS-Eng/ucas-eng.github.io) | [d5e888d](https://github.com/UCAS-Eng/ucas-eng.github.io/tree/d5e888dcdaa0aad609276461c08678d33e109bd0) | [2809f26](https://github.com/UCAS-Eng/ucas-eng.github.io/commit/2809f26a55be0add9a61e2494d0d9496d782011c) | 5138 · 5139 | 역방향 이동한 아랍어 메뉴의 닫기와 포커스 복귀 |
| [CAPTA](https://github.com/Maxitelmo/capta-web) | [62afb85](https://github.com/Maxitelmo/capta-web/tree/62afb85a780b9ae6fe49110ae8772f7791d0365f) | [e6af5d9](https://github.com/Maxitelmo/capta-web/commit/e6af5d9139dfd6a36296ebe97c2f28e1b63fe5ee) | 5140 · 5141 | 스페인어 탐색 메뉴에서 Escape로 닫기 |
| [Aggarwal Jewellers](https://github.com/ashudhanda/aggarwaljeweller) | [e6bd845](https://github.com/ashudhanda/aggarwaljeweller/tree/e6bd845e65f0bb257dd96cfe678e296c44f4e9a8) | [5b9ecf8](https://github.com/ashudhanda/aggarwaljeweller/commit/5b9ecf87cad8de7d56501fd83e84714461a9f371) | 5142 · 5143 | 컬렉션으로 이동하고 메뉴 닫기 |
| [Felicia Funay](https://github.com/feodorafunay/portfolio) | [abfb8a8](https://github.com/feodorafunay/portfolio/tree/abfb8a8c9e5ffa2784177d577970177379f9949d) | [17af7fe](https://github.com/feodorafunay/portfolio/commit/17af7fec5a8db078ca92c43405ef9a89be1c9364) | 5144 · 5145 | 마지막 메뉴 항목에서 Escape로 닫기 |
| [Keerthi Sreenivas](https://github.com/Keerthi-Sreenivas/Keerthi-Sreenivas.github.io) | [fd0d906](https://github.com/Keerthi-Sreenivas/Keerthi-Sreenivas.github.io/tree/fd0d906dcdc6c32c64f963159f1b65a5e709a810) | [275edf3](https://github.com/Keerthi-Sreenivas/Keerthi-Sreenivas.github.io/commit/275edf3d228fdf6c3ba23ba5d2a6951171885b72) | 5146 · 5147 | 모바일 메뉴의 Escape 입력 처리 |
| [NeuronCraft.ai](https://github.com/NeuronCrafts/publicsite) | [14786dd](https://github.com/NeuronCrafts/publicsite/tree/14786dd0a8fb95f6f71895c241741d22536a2990) | [21c5abb](https://github.com/NeuronCrafts/publicsite/commit/21c5abbf74ac61f9966cd6c40d3adb7089633c37) | 5148 · 5149 | 서비스 소개로 이동하고 메뉴 닫기 |
| [Filippo Gerbino](https://github.com/GerboPawa/Portfolio) | [60e9dbe](https://github.com/GerboPawa/Portfolio/tree/60e9dbe81bd5e15f35c0e48e4b794e971b0591eb) | [2f49fad](https://github.com/GerboPawa/Portfolio/commit/2f49fad0cefd0d1ff84775c552b9ca945cc04215) | 5150 · 5151 | 음악 포트폴리오 탐색 메뉴 닫기 |
| [First Year Foundations](https://github.com/talnoga-png/first-years-foundations) | [46781c7](https://github.com/talnoga-png/first-years-foundations/tree/46781c7374c23e36a6f02162b1a9961996ac61b7) | [73df273](https://github.com/talnoga-png/first-years-foundations/commit/73df2731f589ffbd6a244a2b2dde3b30c2725e03) | 5152 · 5153 | 역방향 이동 후 메뉴 버튼으로 복귀 |

## 선정과 판정

- 공개 커밋의 변경 설명에서 모바일 메뉴를 수정한 후보를 수집했다. 이전 평가에 쓰인 프로젝트와 중복되는 저장소, 원본 화면을 로컬에서 재현하기 어려운 경우, 수정 전후의 판정이 같았던 경우를 제외했다. 모델의 사전학습 데이터에 포함됐는지는 알 수 없다.
- Escape로 메뉴를 닫는 검사 10건에는 Tab으로 들어간 사례 2건과 Shift+Tab으로 역방향 이동한 사례 3건이 포함된다. 이 5건에서는 마지막 키를 누르기 전에 실제로 보이는 메뉴 항목에 포커스가 놓였는지 확인한다. 나머지 5건은 연 직후에 Escape를 누른다.
- Digital Resume는 열기 버튼의 접근성 이름이 ‘Toggle menu’에서 ‘Open menu’로 바뀌었다. 이전 버전은 한 번만 Tab을 누르면 햄버거 버튼에 가려진 닫기 버튼에 초점이 간다. 두 버전 모두 화면에 보이는 링크에 도달하도록 Tab을 두 번 누르는 조건으로 정했다.
- UCAS와 CAPTA는 각각 아랍어와 스페인어 메뉴 이름을 사용한다. 포커스 복귀가 검사 목적에 포함된 경우 메뉴가 닫히고 실제로 보이는 원래 버튼에 포커스가 있어야 정상이다.
- 나머지 2건은 메뉴에서 소개 영역으로 이동한다. 링크 클릭 뒤 메뉴가 사라지고 해당 영역의 제목이 가려지지 않은 채 보여야 통과한다.
- 기준 검사에서는 메뉴가 처음에 닫혀 있고 열기 직후 링크를 누를 수 있는지 확인한다. 판정에는 요소의 실제 크기와 가시성, 중앙 지점의 최상단 요소, 브라우저 포커스를 사용한다. 프로젝트별 선택자와 기준 판정은 탐색기에 전달하지 않는다.
- 12건이 모두 다른 저장소에서 나온 사례이지만 비슷한 메뉴 동작에 집중되어 있다. 모바일 브라우저의 로그인이나 데이터 입력 기능에 대한 결과로 일반화할 수 없다.

## 로컬 재현

Framepick 루트에서 첫 실행 시 원본과 테스트 파일을 검증한다. Python 3.10 이상, Node.js와 저장소의 Playwright 및 Chromium이 필요하다.

```sh
(cd evaluation/discovery_cases/af && shasum -a 256 -c SHA256SUMS)
python3 evaluation/discovery_cases/af/demo.py prepare
python3 evaluation/discovery_cases/af/demo.py check
python3 evaluation/discovery_cases/af/demo.py serve
```

처음 실행할 때만 GitHub에서 지정한 리비전의 원본 정적 파일을 내려받는다. `artifacts/keyboard/af/pinned`에 저장되는 각 리비전의 상대 경로와 파일 내용을 SHA-256으로 검증한다. 불일치가 있으면 그 파일을 변경하지 않고 중단한다. 서버는 127.0.0.1에서만 대기한다.

별도 터미널에서 아래 검사를 실행한다. 각 사례는 새 브라우저 세션에서 실행하며 외부 요청을 차단한다. 모든 조작 순서와 판정이 저장된 기준 기록과 일치해야 한다.

```sh
node evaluation/discovery_cases/af/preflight.mjs
```
