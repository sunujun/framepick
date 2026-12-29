# 모바일 탐색 메뉴의 열림, 닫힘과 키보드 포커스

이전 Framepick 평가에 사용하지 않은 공개 저장소 12개에서 실제 메뉴 동작을 수정한 커밋을 하나씩 선정했다. 각 커밋과 그 직전의 단일 부모 커밋을 짝지어 390 × 844 크기의 Chromium에서 동일한 사용자 목표를 검사한다. 확인 대상은 실제 결함 12건과 수정된 정상 사례 12건이다.

| 프로젝트 | 수정 전 | 수정 후 | 로컬 포트 | 사용자 목표 |
| --- | --- | --- | --- | --- |
| [Atelier JW](https://github.com/ox8884/atelier-jw-website) | [4b6b53a](https://github.com/ox8884/atelier-jw-website/tree/4b6b53a865b7e03eaf2a6debda048cdba55a150d) | [cc0e340](https://github.com/ox8884/atelier-jw-website/commit/cc0e340053fcd5548928145be9001efc1b6742f6) | 5230 · 5231 | 메뉴 안에서 Tab을 누른 뒤 닫고 버튼으로 복귀 |
| [From Friction to Initiative](https://github.com/wenjygal/from-friction-to-initiative) | [b206707](https://github.com/wenjygal/from-friction-to-initiative/tree/b206707869a52c7a6a7a836fbec38aef3b8782cf) | [61edaf9](https://github.com/wenjygal/from-friction-to-initiative/commit/61edaf9327f2ac220c3ffb8422e52d4ed5453667) | 5232 · 5233 | 히브리어 목차 패널을 Escape로 닫기 |
| [PT Bayu Bagus Bakery](https://github.com/dyokism/PTBayuBagusBakery) | [b5949a8](https://github.com/dyokism/PTBayuBagusBakery/tree/b5949a8aa25c647e3a55808d9491c6f94359b4e8) | [bb19321](https://github.com/dyokism/PTBayuBagusBakery/commit/bb19321a84b6fffcff8b58dafa00335c42cbc1c5) | 5234 · 5235 | 첫 메뉴 항목에서 닫고 메뉴 버튼으로 복귀 |
| [Calculator Boss](https://github.com/sunnyarafatweb/My-Calculator) | [ace4f09](https://github.com/sunnyarafatweb/My-Calculator/tree/ace4f09697e49aaff07a89632a55e587105dc3ee) | [cc107eb](https://github.com/sunnyarafatweb/My-Calculator/commit/cc107ebb126c54fe2a915511d3f8907bee4a0b73) | 5236 · 5237 | 메뉴를 열면 계산기 목록 링크가 표시되는지 확인 |
| [Caccio Profile](https://github.com/matatabi3126/my-first-site) | [92bbfe6](https://github.com/matatabi3126/my-first-site/tree/92bbfe6f3892f605fbf87ba687deed1b8fb297cd) | [8beceee](https://github.com/matatabi3126/my-first-site/commit/8beceeec5a76881154323542421193d8105d413d) | 5238 · 5239 | 모바일 메뉴를 연 직후 첫 링크로 포커스 이동 |
| [Culinary Revolutionary](https://github.com/CanadaOrNaw/culinary-revolutionary-website) | [792bd43](https://github.com/CanadaOrNaw/culinary-revolutionary-website/tree/792bd4366fa3f208f67c281f7fdf4f19c0f9328b) | [e6e98a3](https://github.com/CanadaOrNaw/culinary-revolutionary-website/commit/e6e98a35222c5713abf19ef866b7fb22ef972306) | 5240 · 5241 | 셰프 서비스 메뉴에서 Escape로 닫기 |
| [Scenic Forests](https://github.com/forbiddenlink/scenic-forests) | [8f91b84](https://github.com/forbiddenlink/scenic-forests/tree/8f91b846c186acb3a27b58fa6fa0e1995408f954) | [8d71b82](https://github.com/forbiddenlink/scenic-forests/commit/8d71b82c8805970d07bb1855c46a1843649073c6) | 5242 · 5243 | 첫 링크에서 메뉴를 닫으면 버튼으로 포커스 복귀 |
| [Sandeep Sundaram](https://github.com/sandeepsundaram/sandeepsundaram.github.io) | [0642a08](https://github.com/sandeepsundaram/sandeepsundaram.github.io/tree/0642a0872e9e4786b5de98a95ccd99a582bcdbf0) | [93e1ce6](https://github.com/sandeepsundaram/sandeepsundaram.github.io/commit/93e1ce6001fad33c14a46210a01f5f57974edf7a) | 5244 · 5245 | Tab 두 번 이동하고 메뉴 닫기 및 포커스 복귀 |
| [Manuel Domínguez](https://github.com/manudomdd/manudomdd.github.io) | [511f6f6](https://github.com/manudomdd/manudomdd.github.io/tree/511f6f60d718a3e975213beea5984295630c69f0) | [18579d7](https://github.com/manudomdd/manudomdd.github.io/commit/18579d709301324063a5096826b5d9bf9fabfba6) | 5246 · 5247 | 스페인어 모바일 메뉴에서 첫 링크로 이동하고 닫기 |
| [Big Cookies](https://github.com/waevciuwecp/big-cookies) | [0a387a2](https://github.com/waevciuwecp/big-cookies/tree/0a387a25b398e67f67df4b8ac0e4b1375e82a402) | [2aa8597](https://github.com/waevciuwecp/big-cookies/commit/2aa8597733e0a63ddcf7c3b5aea2290f2a0dbe64) | 5248 · 5249 | 두 번째 메뉴 링크에서 Escape로 메뉴 닫기 |
| [Magic Voyage](https://github.com/annkky/MAGIC-VOYAGE) | [46fa3ef](https://github.com/annkky/MAGIC-VOYAGE/tree/46fa3efad1e2882675889655a4e2c542acab3a73) | [66adf3b](https://github.com/annkky/MAGIC-VOYAGE/commit/66adf3bb2ecc060026490d069af03cac81e50fc6) | 5250 · 5251 | 러시아어 여행 메뉴를 Escape로 닫기 |
| [Peter Mark](https://github.com/ptemark/PersonalWebsite) | [3fed15a](https://github.com/ptemark/PersonalWebsite/tree/3fed15a10511a5257cde673a4fa8f487d89a6280) | [9e89412](https://github.com/ptemark/PersonalWebsite/commit/9e8941253bc7a179c4a3975fa275a0d1867d5472) | 5252 · 5253 | 모바일 내비게이션을 닫으면 메뉴 버튼으로 포커스 복귀 |

## 선정 및 검증 기준

- GitHub의 공개 커밋 검색 결과와 앞서 검색 후보로만 수집한 메타데이터에서 일치하는 수정 사례를 찾았다. 이미 평가에 사용한 저장소는 제외했다. GitHub에 기록된 수정 커밋 및 직전 커밋의 ID를 대조했고, 원본 정적 파일을 수정하지 않았다. 기반 모델의 사전 학습 데이터에 포함되었는지는 알 수 없다.
- 한 프로젝트는 메뉴를 열었을 때 계산기 링크가 보이는지, 다른 한 프로젝트는 메뉴를 열자마자 첫 번째 링크에 키보드 포커스가 있는지 확인한다.
- 나머지 10개 프로젝트는 키보드로 모바일 메뉴를 닫는 동작을 검사한다. 이 중 6개는 Tab으로 한 번 또는 두 번 이동한 뒤 실제 메뉴 항목에 포커스가 놓인 것을 확인하고 Escape를 입력한다. 나머지 4개는 메뉴를 연 직후 Escape를 입력한다. 10개 중 5개는 메뉴가 닫힌 뒤 열기 버튼에 포커스가 남아 있거나 돌아왔는지도 확인한다.
- 기준 검사에서는 가시성, 크기, 화면 경계, 요소 중앙을 가리는 다른 요소 유무, 실제 포커스 위치를 확인한다. 수정 전후 같은 동작으로 결함과 정상 상태가 각각 확인된 쌍만 포함했다. 각 검사에서 원본의 자바스크립트 실행 오류가 없는지도 점검한다.
- 프로젝트별 선택자와 정답 조건은 기준 검사에서만 사용한다. 서비스에서는 사용자가 입력한 목표와 화면 정보로 탐색한다. 이 표본에는 모바일 화면에 키보드를 연결한 사용 시나리오가 많다. 터치 조작, 실제 휴대폰의 브라우저, 서버에 의존하는 흐름은 별도로 검증해야 한다.

## 재현 방법

Python 3.10 이상과 Framepick의 Playwright 및 Chromium이 필요하다. 저장소 루트에서 실행한다.

```sh
(cd evaluation/discovery_cases/ai && shasum -a 256 -c SHA256SUMS)
python3 evaluation/discovery_cases/ai/demo.py prepare
python3 evaluation/discovery_cases/ai/demo.py check
python3 evaluation/discovery_cases/ai/demo.py serve
```

첫 준비 시 누락된 원본은 GitHub에서 내려받는다. 각 스냅샷의 상대 경로와 파일 내용을 SHA-256으로 검증하며 기존 파일과 검증값이 다르면 중단한다. 로컬 파일은 `artifacts/trace/ai/pinned/`에 보관한다. 서버는 127.0.0.1 주소에서만 요청을 받는다.

다른 터미널에서 다음 검사를 실행한다. 사례별로 별도의 브라우저 세션을 만들고 외부 요청을 차단한다. 두 번 모두 조작 경로와 판정 근거가 `preflight.json`과 일치해야 한다.

```sh
node evaluation/discovery_cases/ai/preflight.mjs
node evaluation/discovery_cases/ai/preflight.mjs
```
