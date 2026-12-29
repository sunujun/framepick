# 모바일 메뉴의 소속 영역과 포커스

이전 Framepick 평가에 등장하지 않은 공개 저장소 12개를 골라 실제 결함 12건과 수정본 12건을 준비했다. Chromium에서 390 × 844 크기로 화면을 열고 각 쌍에 같은 조작을 수행한다. 다음 표의 링크에서 원본과 수정 내역을 확인할 수 있다.

| 프로젝트 | 수정 전 | 수정 후 | 로컬 포트 | 사용자 목표 |
| --- | --- | --- | --- | --- |
| [Executive Destiny Productions](https://github.com/pastorcurtis/executive-destiny-productions) | [e80e79d](https://github.com/pastorcurtis/executive-destiny-productions/tree/e80e79d9fb7d1d8b2a648222369c3126670775b5) | [24e7986](https://github.com/pastorcurtis/executive-destiny-productions/commit/24e798666f320a7c9295004c6431dd3d1320fb4f) | 5330 · 5331 | 메뉴 첫 항목에서 Escape로 닫고 버튼으로 복귀 |
| [GCC LLC](https://github.com/greenccllc/gcc-web) | [1f24af2](https://github.com/greenccllc/gcc-web/tree/1f24af20bd917ed19450538943aa8a2c1c5bb507) | [46743e5](https://github.com/greenccllc/gcc-web/commit/46743e5e13ab9998be106207c716f2e0cb7d86b2) | 5332 · 5333 | 모바일 메뉴 안에 견적 링크가 나타나는지 확인 |
| [Universal Appliances Repair](https://github.com/TesterBaku/appliance-repair-website) | [b1ad82b](https://github.com/TesterBaku/appliance-repair-website/tree/b1ad82b3e0be6a000f8fc250df30ac1ab07390ab) | [b367b45](https://github.com/TesterBaku/appliance-repair-website/commit/b367b457caa6e539c6533b130aaee18250b40401) | 5334 · 5335 | 메뉴 버튼에서 역방향으로 이동하면 메뉴 안의 수리 예약 링크에 도달 |
| [Co Digit](https://github.com/marino143/codigit-web) | [a6abde6](https://github.com/marino143/codigit-web/tree/a6abde66ebd0e56ef7ff8529806785920949a20a) | [e8e038c](https://github.com/marino143/codigit-web/commit/e8e038c1fec3ccb0d68cae0001cfda80773ad26b) | 5336 · 5337 | 전체 화면을 덮은 모바일 메뉴를 Escape로 닫기 |
| [Buffalo Collective](https://github.com/BuffaloCollective/bc-website) | [1d436e3](https://github.com/BuffaloCollective/bc-website/tree/1d436e378913feb2031f702f8adfe41f08e171e7) | [b077cf9](https://github.com/BuffaloCollective/bc-website/commit/b077cf95b710589e21656ff53d3bce04ef358981) | 5338 · 5339 | 내비게이션 메뉴가 열리면 About 링크로 포커스 이동 |
| [Mamoor Ahmad](https://github.com/mamoor123/mamoor123.github.io) | [ab5ab48](https://github.com/mamoor123/mamoor123.github.io/tree/ab5ab48b23bab4166d5ac1ea517014947b56a89c) | [f3bd979](https://github.com/mamoor123/mamoor123.github.io/commit/f3bd979ef6502ddba02c0b3a2f1dba1f7f3fc20f) | 5340 · 5341 | 모바일 메뉴 두 번째 링크에서 Escape로 닫고 포커스 복귀 |
| [Aïssatou BA](https://github.com/Asta2412/Portfolio-AISSATOU-BA) | [9b07167](https://github.com/Asta2412/Portfolio-AISSATOU-BA/tree/9b07167732c1dfee0f1a9c64557a9bb4aab360b4) | [0feda9d](https://github.com/Asta2412/Portfolio-AISSATOU-BA/commit/0feda9d23803c2f988ba449b28e96af452ac52fc) | 5342 · 5343 | 프랑스어 메뉴 첫 링크에서 Escape로 닫기 |
| [Kyeong Hun Yang](https://github.com/kyeong6250/kyeong6250.github.io) | [298f366](https://github.com/kyeong6250/kyeong6250.github.io/tree/298f3665efcc51a771e50894e16eb836807fc306) | [07a3e6b](https://github.com/kyeong6250/kyeong6250.github.io/commit/07a3e6be675d9e28273a0da69fed66150d4a1192) | 5344 · 5345 | 메뉴의 연락처 링크에서 닫고 메뉴 버튼으로 복귀 |
| [Mohammad Ameerah](https://github.com/moh05-a/moh05-a.github.io) | [9f7e91b](https://github.com/moh05-a/moh05-a.github.io/tree/9f7e91b8f080a3b62d4dd42e0e7682055f08154e) | [9188f96](https://github.com/moh05-a/moh05-a.github.io/commit/9188f96ebfcfaeb3f4b9f6a17931c3ea928d6b1e) | 5346 · 5347 | 모바일 내비게이션을 Escape로 닫기 |
| [Travis Bradberry](https://github.com/youfun88/travisbradberry) | [8ec9ca0](https://github.com/youfun88/travisbradberry/tree/8ec9ca04eb3d732b57de7855e94c25739514ca75) | [7e4e485](https://github.com/youfun88/travisbradberry/commit/7e4e4852b2ba928b06361eec6d847fd5d8c27db1) | 5348 · 5349 | 메뉴의 두 번째 링크에서 Escape로 닫고 버튼으로 복귀 |
| [LiSync](https://github.com/Ivancl72/lisync) | [8cbea87](https://github.com/Ivancl72/lisync/tree/8cbea87ec055c86c0a7236f84640691968252657) | [5e166f4](https://github.com/Ivancl72/lisync/commit/5e166f4a6233c85da08590cbb10b285c45ed6111) | 5350 · 5351 | 스페인어 메뉴의 첫 번째 링크에서 Escape로 닫기 |
| [Result Language School](https://github.com/Egorka09-ai/Site-School-) | [53af86f](https://github.com/Egorka09-ai/Site-School-/tree/53af86ff061994786bc947b10688386693140f4b) | [7a38977](https://github.com/Egorka09-ai/Site-School-/commit/7a389774ada6b0b9024af28b9f6c8b9a60ce4987) | 5352 · 5353 | 러시아어 메뉴가 열리면 첫 링크 Школа로 포커스 이동 |

## 선정 및 검증 기준

- GitHub의 공개 커밋 검색 자료에서 수정 커밋과 직전 단일 부모 커밋을 확인했다. 예전 검색에서 확보한 후보 메타데이터도 사용했다. 이전 탐색 평가에서 사용한 저장소는 제외했다. 기반 모델이 이 프로젝트를 학습한 적이 있는지는 확인할 수 없다.
- GCC LLC에서는 첫 클릭 직후 메뉴 안에 Estimator 링크가 보이는지 검사한다. Buffalo Collective와 Result Language School에서는 메뉴 안의 첫 링크인 About과 Школа로 포커스가 이동하는지 본다. Universal Appliances Repair에서는 같은 이름의 예약 링크가 여러 위치에 있다. 열기 버튼에서 Shift+Tab을 눌러 열린 메뉴의 마지막 Book a Repair 링크에 도달해야 통과한다.
- 나머지 8개 프로젝트에서는 Escape로 메뉴를 닫는다. 이 중 6개는 Tab이나 Shift+Tab으로 메뉴 링크에 도달한 뒤 닫는다. 이때 사용자가 목적지를 지정했다면 링크 이름과 포커스 일치 여부도 점검한다. 4개는 닫은 뒤 포커스가 열기 버튼에 돌아오는지까지 확인한다.
- 메뉴에 속한 링크의 영역, 화면 경계, 크기, 가려짐 여부와 실제 포커스 위치를 검사한다. 조작 후 자바스크립트 오류가 발생하거나 같은 경로에서 수정 전 결함과 수정 후 정상 동작이 확인되지 않는 쌍은 제외했다. 선택자와 판정 조건은 기준 검사 전용이다.
- 11개는 해당 커밋의 정적 자산을 사용했다. 미디어가 많은 Universal Appliances Repair는 양쪽 모두 같은 경로의 홈페이지, 사이트 스크립트, 분석 스크립트, 첫 화면 대표 이미지만 사용했다. 홈페이지의 스타일은 문서 안에 있다. 원본 HTML과 스크립트는 수정하지 않았다. 외부 요청은 차단하므로 외부 폰트와 일부 이미지는 실제 배포 화면과 다를 수 있다.
- 이 결과는 모바일 화면 크기에서 브라우저 클릭과 키보드를 사용한 기록이다. 실기기 터치와 서버를 거치는 흐름은 평가 범위에서 제외했다.

## 재현 방법

Python 3.10 이상과 Framepick의 Playwright 및 Chromium이 필요하다. 저장소 루트에서 실행한다.

```sh
(cd evaluation/discovery_cases/al && shasum -a 256 -c SHA256SUMS)
python3 evaluation/discovery_cases/al/demo.py prepare
python3 evaluation/discovery_cases/al/demo.py check
python3 evaluation/discovery_cases/al/demo.py serve
```

첫 준비 시 누락된 원본은 GitHub에서 내려받는다. 각 스냅샷의 상대 경로와 파일 내용을 SHA-256으로 검증하며 기존 파일과 검증값이 다르면 중단한다. 로컬 파일은 `artifacts/scope/al/pinned/`에 보관한다. 서버는 127.0.0.1 주소에서만 요청을 받는다.

다른 터미널에서 다음 검사를 실행한다. 사례별로 별도의 브라우저 세션을 만들고 외부 요청을 차단한다. 두 번 모두 조작 경로와 판정 근거가 `preflight.json`과 일치해야 한다.

```sh
node evaluation/discovery_cases/al/preflight.mjs
node evaluation/discovery_cases/al/preflight.mjs
```
