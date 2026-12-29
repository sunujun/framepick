# 그룹 ah · 첫 방문과 섹션 내 키보드 포커스

Framepick의 기존 탐색 평가에 포함되지 않은 공개 저장소 12개를 골랐다. 각 수정 커밋의 직전 부모 커밋을 GitHub에서 확인하고 두 버전에 똑같은 조작을 적용했다. 수정 전 결함 12건과 수정 후 대조군 12건을 검사한다. 새 프로젝트의 기준은 Framepick의 평가 이력이며 기반 모델의 사전 학습 자료는 확인할 수 없다.

| 프로젝트 | 수정 전 | 수정 후 | 기대 동작 |
| --- | --- | --- | --- |
| [Aventra AI](https://github.com/Larsonjames811/Aventra-ai) | [9a25a23](https://github.com/Larsonjames811/Aventra-ai/tree/9a25a23aaf1a310d2feac6848638842df689aa5e) | [7aa8669](https://github.com/Larsonjames811/Aventra-ai/commit/7aa8669501ad48074332db53f7ab27434bac03cf) | 첫 Tab으로 How It Works보다 먼저 Skip to main content 링크에 도달한다. |
| [Kaan Can Güner](https://github.com/Kcguner/profile) | [7e9b132](https://github.com/Kcguner/profile/tree/7e9b13213d6e70b64fe11d34bb6cdfaaa348bbdf) | [d26c16e](https://github.com/Kcguner/profile/commit/d26c16ee1835e96f7e47c05b2ac5c24172622c78) | 터키어 홈에서 로고보다 먼저 İçeriğe geç 링크에 키보드로 접근한다. |
| [Give&Grow International](https://github.com/SebasGiveandGrow/givegrow-website) | [938115c](https://github.com/SebasGiveandGrow/givegrow-website/tree/938115cf918039bb88cfa4a4ea96c51a35864112) | [85fe89c](https://github.com/SebasGiveandGrow/givegrow-website/commit/85fe89cda7ea2de9acd28afdb0d2125c4dea02cb) | 중복된 본문 바로가기를 거치지 않고 두 번째 Tab이 Give&Grow 로고로 이동한다. |
| [Umliva](https://github.com/Umliva/umliva.github.io) | [6393a80](https://github.com/Umliva/umliva.github.io/tree/6393a80c0852be7ab7349ca18492db0ade582814) | [5fe08d0](https://github.com/Umliva/umliva.github.io/commit/5fe08d03291ee8de59bee20882d3eb3fcb6f9356) | 독일어 홈에서 로고보다 먼저 Zum Inhalt springen 링크에 접근한다. |
| [Santhosh Kumar N](https://github.com/santhosh12133/Personal-portfolio) | [4c64e25](https://github.com/santhosh12133/Personal-portfolio/tree/4c64e25fc2de5559968501de38d73ff3994a3772) | [1163a52](https://github.com/santhosh12133/Personal-portfolio/commit/1163a525676fef78ee69102c485396fb88e17c01) | 첫 Tab으로 Home 메뉴보다 먼저 Skip to content 링크를 표시한다. |
| [Course Adder Helper OUSL](https://github.com/kelum-dev/course-adder-helper-OUSL) | [3940823](https://github.com/kelum-dev/course-adder-helper-OUSL/tree/39408231b037a3a650bf72a65147ce2013c138c1) | [7595876](https://github.com/kelum-dev/course-adder-helper-OUSL/commit/7595876a828f8708c09e22ad33752c5d49ad8c3c) | 과목 업로드 탭에서 Shift+Tab을 한 번 누르면 Statistics 탭 대신 파일 추가 영역이 포커스를 받는다. |
| [InovaShot](https://github.com/Luiza140528/InovaShot) | [d237e8a](https://github.com/Luiza140528/InovaShot/tree/d237e8a8bc96a868383085007d9f2019b0bbc7e9) | [c9c3704](https://github.com/Luiza140528/InovaShot/commit/c9c37047a696086dd2beb90bcecf7f6882007657) | FAQ 위치에서 Tab을 한 번 누르면 풋터까지 건너뛰지 않고 첫 질문을 선택할 수 있다. |
| [Chami Photography](https://github.com/Chami537/chami537.github.io) | [4907bac](https://github.com/Chami537/chami537.github.io/tree/4907baced9336304b706ba2b57aff1ed95f3d519) | [6c93e37](https://github.com/Chami537/chami537.github.io/commit/6c93e3759ecb205eaddd6aef72106d4a6e11ea23) | 사진 섹션에서 두 번째 Tab으로 태그 필터 Sky에 접근한다. |
| [Arch Essentials](https://github.com/steven6443/archess) | [c5538fc](https://github.com/steven6443/archess/tree/c5538fc68ebf1dc9d3b1af013b277be4e0e33caa) | [85c6551](https://github.com/steven6443/archess/commit/85c6551ecb49dbbb133098f9c9d9fb016058a90a) | Philosophy 위치에서 Tab으로 Simplicity 카드에 도달한다. |
| [Светлана](https://github.com/sveguru27/sites-portfolio) | [8d9d8ce](https://github.com/sveguru27/sites-portfolio/tree/8d9d8ce0b237d4842d90a49fb20b5d62b154e7a0) | [b014d50](https://github.com/sveguru27/sites-portfolio/commit/b014d50745f4d2ed59e753a66e2898f83d58e90d) | 모바일에서 네 번째 Tab을 누르면 닫힌 메뉴의 숨은 링크를 건너뛰고 Telegram 문의 링크에 도달한다. |
| [Homerun Practice](https://github.com/chassejs/homerun-practice-app) | [80f582d](https://github.com/chassejs/homerun-practice-app/tree/80f582de1b363d811a2eb0f943c125f5857b06b9) | [b531513](https://github.com/chassejs/homerun-practice-app/commit/b531513430673d7c34188d8422b2096b52930bb6) | 화면 시작점에서 Tab을 다섯 번 누르면 훈련 검색창으로 건너뛰던 포커스가 Skill Plans 탭에 도달한다. |
| [axisrow](https://github.com/axisrow/axisrow.github.io) | [94fbd59](https://github.com/axisrow/axisrow.github.io/tree/94fbd595bab600974f3f1e22cb8cf8d6521ce775) | [6ef915d](https://github.com/axisrow/axisrow.github.io/commit/6ef915d4e7df4c07a621ec141faa225667cfda3e) | 마지막 Shift+Tab이 닫힌 효과 설정 패널의 Reset 버튼에 빠지지 않고 하단의 Demoscene Classics 링크로 이동한다. |

## 재현 방법

Framepick 루트에서 실행한다. 최초 실행 시 정적 원본을 내려받아 `artifacts/trace/ah/sites`에 저장한다. 기존 스냅숏의 파일이나 해시가 다르면 덮어쓰지 않고 중단한다.

```sh
python3 evaluation/discovery_cases/ah/demo.py prepare
python3 evaluation/discovery_cases/ah/demo.py check
python3 evaluation/discovery_cases/ah/demo.py serve
```

서버는 127.0.0.1의 5200–5223 포트에서만 동작한다. 실행 중인 상태로 새 터미널에서 다음 명령을 실행한다. Chromium과 Playwright가 필요하다.

```sh
node evaluation/discovery_cases/ah/preflight.mjs
```

- [검사 정의](cases.json)에 원본 커밋, 화면 크기, 목표, 기준 키 입력 순서와 주소를 기록했다. [파일 목록](snapshots.json)에 원본의 상대 경로와 파일 내용을 반영한 SHA-256을 버전별로 기록했다.
- [독립 검사](preflight.mjs)는 새 Chromium 세션을 열어 390 × 844 또는 1280 × 800 크기에서 Tab 또는 Shift+Tab 키를 입력한다. [기준 판정](oracle.mjs)은 실제 활성 요소, 표시 여부, 겹침과 대상의 고유성을 확인한다. 본문 바로가기 링크는 이동 대상이 문서에 존재하는지도 확인한다. 정답 정보와 기준 동작은 평가에만 사용한다.
- [기준 결과](preflight.json)와 경로, 버전, 판정, 설명을 대조한다. 평가 소스에서 결함을 따로 삽입한 사례는 없다. 본문 바로가기 링크가 아예 없던 수정 전 사례 4건을 포함한다.
- 브라우저 외부 연결은 차단했다. 일부 이미지, 영상, 외부 글꼴과 서버 기능은 제공하지 않는다. 링크 활성화 후의 동작, 양식 전송, 파일 업로드, 결제 등은 검사하지 않는다. 키보드 이동을 다룬 정적 화면 사례이므로 전체 웹의 결함 분포를 대표하지 않는다.
