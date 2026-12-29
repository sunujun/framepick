# 그룹 an · 키 입력 뒤 실제로 포커스를 받는 요소 검증

Framepick의 이전 UI 탐색 평가에서 쓰지 않은 공개 저장소 12개를 골랐습니다. 각 수정 커밋의 직전 부모와 수정본에 같은 화면 크기, 시작 위치, 목표, 키 입력을 적용했습니다. 두 버전에 모두 같은 기준으로 실제 포커스와 요소의 소속 영역을 확인했습니다.

| 프로젝트 | 수정 전 | 수정 후 | 확인한 동작 |
| --- | --- | --- | --- |
| [Destinara Travel](https://github.com/jaynichols-sudo/destinaratravel) | [142a321](https://github.com/jaynichols-sudo/destinaratravel/tree/142a32159b7682cf9b6dc2c15f70fb7186212284) | [5c7cd08](https://github.com/jaynichols-sudo/destinaratravel/commit/5c7cd0815d1c85ef43e1f5ea86001551e866d154) | 첫 질문에서 Tab을 누르면 갤러리 사진을 건너뛰어 해변을 고르는 첫 번째 선택지에 도달한다. |
| [Web CAS](https://github.com/hendr15k/bookish-waffle) | [e74c135](https://github.com/hendr15k/bookish-waffle/tree/e74c135f75f357dc4790122b3ea113ca193bfe4c) | [7d2f796](https://github.com/hendr15k/bookish-waffle/commit/7d2f796e10041af723a6b19719633117d4439d55) | App Mode 버튼을 클릭하고 Tab을 누르면 도구 목록의 Calculator 카드에 도달한다. |
| [Klaveri](https://github.com/Kaneelirull/Klaveri) | [6986901](https://github.com/Kaneelirull/Klaveri/tree/6986901c690c35fd4cdc50856bcff9c6d4263750) | [ad5c4cc](https://github.com/Kaneelirull/Klaveri/commit/ad5c4cca46b5289d291cb07e4bbc341d683e7cbb) | 모바일 첫 Tab으로 게임을 실행하는 링크보다 먼저 Klaviatuuri Kangelane 카드 자체에 도달한다. |
| [Obelisk Miner Event Sim](https://github.com/krynczak/obelisk-miner-event-sim) | [29a3ff0](https://github.com/krynczak/obelisk-miner-event-sim/tree/29a3ff0f3ec0c84c7c37d90a12b6ed6379654b92) | [a721fc7](https://github.com/krynczak/obelisk-miner-event-sim/commit/a721fc7a302981ef235ca38d9234a985c4bdd4c1) | Changelog를 연 뒤 Shift+Tab을 누르면 열린 창 안의 닫기 버튼에 포커스가 남는다. |
| [Percentage & Math Calculator](https://github.com/danhmujar/Calculator) | [3ade1d2](https://github.com/danhmujar/Calculator/tree/3ade1d24103869e194bdb75c0cbd03b37af91760) | [f0ffab2](https://github.com/danhmujar/Calculator/commit/f0ffab2cdd74492e97e3f56426d25746de7e7dec) | 키패드 영역에서 Shift+Tab을 누르면 기록 버튼보다 먼저 숫자 0이 표시된 계산 결과에 도달한다. |
| [Tungston](https://github.com/MrSS-jpg/tungston) | [4b590e7](https://github.com/MrSS-jpg/tungston/tree/4b590e76584f1a90c3eb832ad06183c793f9abcc) | [0e7c9dd](https://github.com/MrSS-jpg/tungston/commit/0e7c9dd5027b91d509ea394288e5a663ae21d99d) | 평점 1점을 클릭하고 오른쪽 방향키를 누르면 같은 별점 그룹 안에서 2점 버튼으로 이동한다. |
| [Koda Studio](https://github.com/HendrickGH/koda-temp) | [b89e188](https://github.com/HendrickGH/koda-temp/tree/b89e1883acacfef21991d6d25d226b67217add88) | [912fc15](https://github.com/HendrickGH/koda-temp/commit/912fc15f3cafac502c8ab75fea311a06bb8c956d) | 스페인어 본문 바로가기에 첫 Tab으로 포커스를 주었을 때 링크가 다른 요소에 가려지지 않는다. |
| [Le Monde des Curieux](https://github.com/sirensnake/curieux-v2) | [128aec5](https://github.com/sirensnake/curieux-v2/tree/128aec560d4f5456b96b33775e4339c373c24c81) | [3cace42](https://github.com/sirensnake/curieux-v2/commit/3cace42693e0b92408c3b98075bc1e87b154fec3) | 첫 Tab으로 Accueil보다 먼저 Aller au contenu principal에 도달한다. |
| [ShopTodo](https://github.com/toasagi/shoptodo-app) | [81694d0](https://github.com/toasagi/shoptodo-app/tree/81694d00c6ef21d0b7059e0cce30faea64291932) | [133197a](https://github.com/toasagi/shoptodo-app/commit/133197a6159c184aee502231578dcda0df2e0843) | 모바일에서 첫 Tab이 영어 선택 버튼에 앞서 일본어 본문 바로가기에 도달한다. |
| [Moonlight](https://github.com/cjkoepke/moonlight-website) | [ae368cd](https://github.com/cjkoepke/moonlight-website/tree/ae368cd340e2ddfeabf963a7d65e6a00e25628f3) | [738ca81](https://github.com/cjkoepke/moonlight-website/commit/738ca8177172c002a3ca690439790ce7c52915e8) | 첫 Tab으로 로고 링크보다 먼저 Skip to content에 도달한다. |
| [Simulador de Inversiones Colombia](https://github.com/wilson-romero/simulador-inversiones) | [7ee999c](https://github.com/wilson-romero/simulador-inversiones/tree/7ee999c95a491d4c72768b818499fc1d96bebd01) | [a5e78f2](https://github.com/wilson-romero/simulador-inversiones/commit/a5e78f2a8d202fe4283bcf81b9b97ad39bfc1ac6) | 첫 Tab으로 파일 다운로드 링크보다 먼저 Saltar al contenido에 도달한다. |
| [Bohdan Krasokha](https://github.com/skv1ce/cv-website) | [bf72112](https://github.com/skv1ce/cv-website/tree/bf72112299de44bf1faad940ae25cc8619a6cec7) | [95cce5d](https://github.com/skv1ce/cv-website/commit/95cce5d303e51e08e1080bba5c403006922169ff) | 독일어 이력 페이지에서 첫 Tab으로 Zum Inhalt springen에 도달한다. |

## 로컬에서 재현하기

Framepick 루트에서 아래 명령을 실행하세요. 첫 명령은 각 커밋에서 필요한 정적 원본만 받아 `artifacts/intent/an/sites`에 저장합니다. 기존 파일은 덮어쓰지 않습니다. [스냅숏 목록](snapshots.json)에 원본 경로와 내용의 SHA-256을 버전별로 기록했습니다.

```sh
python3 evaluation/discovery_cases/an/demo.py prepare
python3 evaluation/discovery_cases/an/demo.py check
python3 evaluation/discovery_cases/an/demo.py serve
```

서버는 127.0.0.1의 5400–5423 포트에서 동작합니다. 새 터미널에서 Chromium과 Playwright로 [독립 검사](preflight.mjs)를 실행하세요.

```sh
node evaluation/discovery_cases/an/preflight.mjs
```

- [검사 정의](cases.json)의 각 버전을 새 브라우저 세션에서 엽니다. 화면은 390 × 844 또는 1280 × 800입니다. [판정 함수](oracle.mjs)는 키 입력 이후 활성 요소의 실제 위치와 표시 여부를 확인합니다. 본문 바로가기는 연결된 대상이 있는지도 검사합니다. 결과는 [저장한 기준값](preflight.json)과 대조합니다.
- 모델의 정답률이나 탐색 결과를 살펴보기 전에 12개 사례를 고정했습니다. 이전 평가에 포함되지 않은 저장소라는 의미이며 모델 사전 학습에 포함됐는지는 확인할 수 없습니다.
- 12건 중 5건은 본문 바로가기가 없었고, 1건은 링크가 포커스를 받아도 가려져 있었습니다. 다른 6건은 선택지, 카드, 대화상자, 계산기, 평점 그룹에서 포커스가 잘못 이동한 사례입니다. 퀴즈와 계산기에서는 두 버전에 공통으로 존재하는 페이지 내 위치를 시작점으로 지정했습니다.
- 각 프로젝트의 수정 커밋과 유일한 직전 부모를 GitHub 기록과 대조하고, 내려받은 정적 파일 74개를 각각 원본과 바이트 단위로 비교했습니다. 페이지 코드를 수정하거나 결함을 주입하지 않았습니다. [검사 파일의 해시](SHA256SUMS)도 확인할 수 있습니다.
- 브라우저에서 다른 출처의 요청과 소켓 연결을 차단했습니다. 일부 이미지, 외부 글꼴, CDN 라이브러리와 백엔드 기능이 빠진 상태에서 양쪽의 같은 화면을 비교했습니다. 별점은 선택한 뒤 키로 이동만 하며 전송하지 않습니다. 이 묶음은 키보드 접근성에 집중한 표본이어서 전체 웹의 결함 유형별 비중을 대표하지 않습니다.
