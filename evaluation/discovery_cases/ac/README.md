# 데스크톱에서 키보드로 접근할 수 있는지 확인하기

두 공개 사이트에서 수정 시점과 바로 앞 부모 커밋을 고정했다. GitHub에서 커밋의 부모 관계와 로컬 페이지를 구성하는 파일 10개를 대조했다. 기존 평가 정의와 로컬 사이트 기록에서 저장소 이름과 커밋 중복은 발견되지 않았다. 모델의 사전학습 여부는 확인할 수 없다.

| 원본 | 수정 전 | 수정 후 | 로컬 포트 |
|---|---|---|---|
| [Srikant FlyRank AI Capstone](https://github.com/srikant-90/flyrank-ai-capstone) | [dd210cc](https://github.com/srikant-90/flyrank-ai-capstone/tree/dd210cc9e60c40803e00d5814123f1350bfb9196) | [8530804](https://github.com/srikant-90/flyrank-ai-capstone/commit/853080447650bf224b82471510c2ccf5486076ee) | [5080](http://127.0.0.1:5080/) → [5082](http://127.0.0.1:5082/) |
| [Prof. Volk’s Office](https://github.com/andrewhvolk/andrewhvolk.github.io) | [ba4ff4f](https://github.com/andrewhvolk/andrewhvolk.github.io/tree/ba4ff4fd3388a0d53a6617d4fe27b48551c7d939) | [9a38231](https://github.com/andrewhvolk/andrewhvolk.github.io/commit/9a382315898ffd5e2aa318eefab75a51c9982e5a) | [5084](http://127.0.0.1:5084/) → [5086](http://127.0.0.1:5086/) |

## 재현

Framepick 루트에서 Python 3.10 이상으로 실행한다.

```sh
python3 evaluation/discovery_cases/ac/demo.py prepare
python3 evaluation/discovery_cases/ac/demo.py check
python3 evaluation/discovery_cases/ac/demo.py serve
```

최초 준비 시 GitHub에서 필요한 파일을 받아 `artifacts/discovery/ac`에 저장한다. 각 경로와 내용으로 계산한 SHA-256 및 평가 파일을 대조한다. 기존 자료가 다르면 덮어쓰지 않고 중단한다. 서버는 127.0.0.1에서만 동작하며 Ctrl+C로 종료한다.

Playwright와 Chromium이 설치된 환경에서 서버를 유지한 채 별도 터미널에서 기준 판정을 다시 확인한다.

```sh
node evaluation/discovery_cases/ac/preflight.mjs
```

## 확인한 동작과 한계

검사마다 Chromium에서 1280 × 800 새 페이지를 열고 키보드로만 이동했다. 외부 요청을 차단해 글꼴이 운영 환경과 다를 수 있다. 예약이나 양식 제출, 외부 링크 이동은 하지 않았다.

- Srikant 사이트의 통화 예약 항목은 수정 전까지 클릭 핸들러가 달린 div였다. 페이지 끝에서 역방향으로 이동하면 이 항목을 건너뛰었다. 수정 후에는 실제 버튼으로 바뀌어 포커스를 받았다. 문의 양식의 이메일 입력란은 두 버전 모두 사이트가 제공하는 `#contact` 경로에서 같은 순서로 도달했다.
- Prof. Volk’s Office는 수정 후 첫 Tab에서 본문으로 이동하는 링크가 보였다. 수정 전에는 이 링크가 없었다. 커뮤니티 영역의 수학 동아리 링크는 두 버전 모두 역방향으로 도달했다.

직접 실행한 Playwright와 `audit/discovery.mjs`의 `openSession` 기준 판정 8건이 모두 일치했다. 결함 2건과 정상 6건이다. 같은 사이트의 서로 다른 버전은 독립적인 프로젝트로 세지 않는다. 판정 범위는 키보드로 해당 요소를 찾고 볼 수 있는지까지다.
