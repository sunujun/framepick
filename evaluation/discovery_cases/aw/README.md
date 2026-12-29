# 검색과 목록 필터의 동작 검증

서로 다른 공개 웹 프로젝트 11개에서 한 개의 부모를 갖는 수정 커밋을 선정했다. 각 프로젝트에서 같은 해상도와 조작으로 이전 버전의 오류와 수정 버전의 정상 동작을 재현한다. 아래 링크로 원본 변경 내용과 이전 코드를 확인할 수 있다.

| 프로젝트 | 수정 전 | 수정 후 | 로컬 포트 | 확인할 동작 |
| --- | --- | --- | --- | --- |
| [Pictogram Kütüphanesi](https://github.com/metuyal/pictograms) | [6459812](https://github.com/metuyal/pictograms/tree/645981242c7315f2e54eb0a7787963d5a139ba89) | [acb28fa](https://github.com/metuyal/pictograms/commit/acb28fae1fff765d29c5064c1fea27d0e295302b) | 5730 · 5731 | 픽토그램 검색에서 일치하는 카드만 남기기 |
| [Studio Magico](https://github.com/MaraCDB/StudioMagico) | [52da5d9](https://github.com/MaraCDB/StudioMagico/tree/52da5d9494053cf2a2888ec7d710cf7689669c4e) | [d13a181](https://github.com/MaraCDB/StudioMagico/commit/d13a1812df4f595283784520c69fdfb604870d9c) | 5732 · 5733 | 동물 색칠 도안만 표시 |
| [Insider Trading Tracker](https://github.com/insideredgepro/insideredgepro.github.io) | [bc147a9](https://github.com/insideredgepro/insideredgepro.github.io/tree/bc147a9fdb3e978d06986b3ea0d73e94c2fd4afb) | [fcf16bf](https://github.com/insideredgepro/insideredgepro.github.io/commit/fcf16bf258e6676d010910f5c705995b324d82b6) | 5734 · 5735 | 종목 검색에 기간 조건 함께 적용하기 |
| [Gevix](https://github.com/farhancc/gevix) | [d15c84d](https://github.com/farhancc/gevix/tree/d15c84d133833303c92e4354d42b78cde50a252d) | [048ba17](https://github.com/farhancc/gevix/commit/048ba1737ca447f0f49737c57d876a601aca9927) | 5736 · 5737 | 엔지니어링 주제의 글만 남기기 |
| [Reshma Ghag](https://github.com/reshmaghag/reshmaghag.github.io) | [42f0392](https://github.com/reshmaghag/reshmaghag.github.io/tree/42f0392bcdb622fae3d285e4734fef5ee1e65300) | [3743caf](https://github.com/reshmaghag/reshmaghag.github.io/commit/3743caf889e2e5736aae3766560bf3586162d735) | 5738 · 5739 | 이전 작품으로 이동해도 외관 분류 유지 |
| [Abuzar Store](https://github.com/ABUZAR-alt/abuzar-storre) | [92a4f83](https://github.com/ABUZAR-alt/abuzar-storre/tree/92a4f832a197413dc3fe8700a6706f356455ef72) | [79759cb](https://github.com/ABUZAR-alt/abuzar-storre/commit/79759cb3dd1882f3e2b4248ecc9ed261c342acb3) | 5740 · 5741 | 알림창을 닫고 디자인 구독 상품만 조회 |
| [IXD Ontario Parks](https://github.com/Shokeent/IXD-Ontario-Parks) | [094aa03](https://github.com/Shokeent/IXD-Ontario-Parks/tree/094aa03de537363b9e9f8d3d6512f92dbf415bff) | [19d2037](https://github.com/Shokeent/IXD-Ontario-Parks/commit/19d2037578076aac5564d89c6bd6c13dd7c554b5) | 5742 · 5743 | 낚시 준비물 선택 시 빈 목록 방지 |
| [H.Y. Portfolio](https://github.com/icegee1976/portfolio) | [eb3f832](https://github.com/icegee1976/portfolio/tree/eb3f83215d7053072801fdcdaae75b55bcff84e5) | [d9827b9](https://github.com/icegee1976/portfolio/commit/d9827b94af2a75c438f8a73da7ad052d1d427461) | 5744 · 5745 | 에이전트로 제작한 응용 프로그램만 표시 |
| [Code Projects](https://github.com/Worldtraveler247/code_projects) | [5db8a26](https://github.com/Worldtraveler247/code_projects/tree/5db8a2644ffbcd7c7b46a7c7525f3a3a20207870) | [e029da3](https://github.com/Worldtraveler247/code_projects/commit/e029da3735bed8cdd0d05f88a6da31c0282c559e) | 5746 · 5747 | 게임 분류에서 체스 프로젝트 검색 |
| [Wind](https://github.com/rock903400-byte/wind) | [f775437](https://github.com/rock903400-byte/wind/tree/f7754373b4275eb9dcda0985eea02050f766cb2f) | [de541e6](https://github.com/rock903400-byte/wind/commit/de541e611dbff8df35b8b1e4bfa7063439c9fa9f) | 5748 · 5749 | 데모 분류에 다른 추천 프로젝트가 남지 않는지 확인 |
| [Malgordon](https://github.com/Ragnahhhhrock/malgordon) | [41adaa7](https://github.com/Ragnahhhhrock/malgordon/tree/41adaa7415ef7123696d461390b48f21f9029bd0) | [f40413c](https://github.com/Ragnahhhhrock/malgordon/commit/f40413cc27c68c84fe4fb4f7c5a198cafdf99cdb) | 5750 · 5751 | 여러 분류에 걸친 퍼즐 게임 표시 |

## 재현 방법

Framepick 루트에서 Python 3, Node.js, Playwright Chromium을 사용한다. 첫 준비 단계에서 누락된 원본 파일만 GitHub에서 내려받는다.

```sh
(cd evaluation/discovery_cases/aw && shasum -a 256 -c SHA256SUMS)
python3 evaluation/discovery_cases/aw/demo.py prepare
python3 evaluation/discovery_cases/aw/demo.py check
python3 evaluation/discovery_cases/aw/demo.py serve
```

다른 터미널에서 다음 명령을 실행하면 22개 버전을 각각 새 브라우저 세션에서 검사한다. 두 차례 모두 [기준 기록](preflight.json)과 동일해야 한다.

```sh
node evaluation/discovery_cases/aw/preflight.mjs
node evaluation/discovery_cases/aw/preflight.mjs
```

## 판정과 한계

- [검사 목적과 조작 순서](cases.json), [판정 함수](oracle.mjs), 기준 기록을 분리했다. 버튼 상태가 바뀌어도 다른 항목이 그대로 보이는 경우가 있어, 스크롤로 볼 수 있는 전체 목록에서 실제로 표시되는 결과의 수와 내용 또는 분류를 확인한다.
- 브라우저는 1280 × 868 Chromium이다. 서버는 127.0.0.1에만 바인딩하며 원격 네트워크, 서비스 워커, 웹소켓과 제출 요청을 차단한다. 외부 폰트·미디어와 서비스 서버의 응답은 검사 대상에서 제외했다.
- 원본은 수정하지 않는다. 일반 프로젝트는 아카이브의 정적 자산을 사용한다. Code Projects와 Malgordon은 [파일 목록](files.json)에 명시한 진입 화면, 스타일, 스크립트만 가져온다. 저장 경로는 `artifacts/functional/aw/pinned/`이며 [스냅샷 해시](snapshots.json)로 경로와 바이트를 확인한다.
- Insider Trading Tracker의 원본 데이터에서 IPWR은 2026년 2월 26일 한 건이다. 실행 날짜가 이 날짜보다 7일 넘게 뒤인 환경에서만 7D 결과가 0건이어야 한다. 기기 시계를 임의로 변경하지 않는다.
- 여러 저장소에서 CSS 표시 규칙이 필터의 숨김 처리를 덮어쓰는 공통 원인이 관찰됐다. 따라서 11개 프로젝트의 검증 결과를 서로 다른 근본 원인 11개 또는 전체 웹사이트의 결함 발생률로 해석하기는 어렵다.
