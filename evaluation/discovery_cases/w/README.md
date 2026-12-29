# 모바일 화면에서 숨겨진 요소로 이동하는 키보드 포커스

두 공개 사이트의 직전 부모 커밋과 실제 수정 커밋을 비교한다. GitHub에서 각 커밋의 부모 관계를 확인하고 정적 페이지를 구성하는 파일 58개를 원본과 대조했다. 사이트의 HTML, CSS, JavaScript는 수정하지 않았다.

| 사이트 | 수정 전 | 수정 후 | 로컬 포트 |
|---|---|---|---|
| [Ascend Roofing Group](https://github.com/sblmetalroofing-oss/Ascend-Roofing-Group) | [762b12d](https://github.com/sblmetalroofing-oss/Ascend-Roofing-Group/tree/762b12d155c1ea6dd432a5f53ace569b87c264b1) | [884b587](https://github.com/sblmetalroofing-oss/Ascend-Roofing-Group/commit/884b587e50a3cf79682dc0adee4ac7809c848068) | [5020](http://127.0.0.1:5020/) → [5022](http://127.0.0.1:5022/) |
| [Notch Apple](https://github.com/VirajSinghChadha/notchapples-site) | [ecd1d09](https://github.com/VirajSinghChadha/notchapples-site/tree/ecd1d09f2558b374b2149f36deccdc57bead23ee) | [ef4c865](https://github.com/VirajSinghChadha/notchapples-site/commit/ef4c865dcdcfeab0d64538a1b1835ce4a7a2d398) | [5024](http://127.0.0.1:5024/) → [5026](http://127.0.0.1:5026/) |

## 재현

Framepick 루트에서 Python 3.10 이상으로 실행한다. 처음 준비할 때는 GitHub 연결이 필요하다.

```sh
python3 evaluation/discovery_cases/w/demo.py prepare
python3 evaluation/discovery_cases/w/demo.py check
python3 evaluation/discovery_cases/w/demo.py serve
```

`prepare`는 `artifacts/discovery/w`에 없는 스냅샷과 평가 파일을 준비한다. `check`는 각 스냅샷의 상대 경로와 내용으로 계산한 SHA-256 및 평가 파일을 확인한다. 기존 자료가 다르면 덮어쓰지 않고 중단한다. `serve`는 검증한 파일만 127.0.0.1에서 제공한다. Ctrl+C로 종료한다.

Playwright와 Chromium을 설치한 환경에서 서버를 유지한 채 별도 터미널에서 다음 명령을 실행한다.

```sh
node evaluation/discovery_cases/w/preflight.mjs
```

## 확인한 동작

각 검사마다 Chromium을 390 × 844의 모바일 화면으로 새로 열고 키보드로만 이동했다. 별도 Playwright 검사와 `audit/discovery.mjs`의 `openSession` 검사에서 8건의 결과가 일치했다. 실제 결함 2건과 정상 6건이다.

- Ascend Roofing Group에서 메뉴가 닫혀 있어도 다섯 번째 Tab이 메뉴 안으로 들어갔다. 수정본은 닫힌 메뉴에 `inert`를 적용해 본문의 무료 견적 링크로 이동한다. 페이지 끝에서 역방향으로 이동할 때는 두 버전 모두 하단의 입스위치 서비스 지역 링크에 도달했다.
- Notch Apple에서 다섯 번째 Tab이 투명한 맨 위로 버튼에 멈췄다. 수정본은 숨긴 버튼에 `visibility: hidden`을 적용해 본문의 다운로드 링크로 이동한다. 네 번째 Tab은 두 버전 모두 모바일 메뉴 버튼에 도달했다.

링크의 포커스와 화면상 노출 여부만 판정했다. 링크를 실행하거나 파일을 내려받거나 양식을 제출하지 않았다. 키보드 포커스 테두리의 시각적 품질은 평가하지 않았다. 외부 요청을 차단해 외부 글꼴이나 분석 스크립트 등은 운영 환경과 다를 수 있다. 두 결함 모두 다섯 번째 Tab에서 나타난다는 표본 한계가 있다.

기존 사이트 목록과 평가 기록에서 두 저장소나 커밋이 발견되지 않았다. Notch Apple 수정은 [다른 저장소](https://github.com/AdityaJainDXB/NotchApples/commit/ef4c865dcdcfeab0d64538a1b1835ce4a7a2d398)에도 같은 커밋으로 존재해 한 프로젝트로만 집계했다. 사전학습 데이터에 포함됐는지는 확인할 수 없다.
