# 그룹 aa · Mortgage Tool Kit

[수정 커밋](https://github.com/BrewerIndustries/mortgage-tool-kit/commit/ba78b6ea52a56d5a13f9b050c858755f7e05474f)과 [첫 번째 부모 커밋](https://github.com/BrewerIndustries/mortgage-tool-kit/commit/28a9c1941692692d0c0c53f38cda29489abc2e29)의 정적 페이지를 그대로 사용한다. 게스트 사용자가 여는 설정 창에서 키보드 동작과 정상 대조 동작을 확인한다.

저장소 루트에서 다음 명령을 순서대로 실행한다.

```sh
python3 evaluation/discovery_cases/aa/demo.py prepare
python3 evaluation/discovery_cases/aa/demo.py check
python3 evaluation/discovery_cases/aa/demo.py serve
```

수정 전 주소는 http://127.0.0.1:5064/ 이며 수정 후 주소는 http://127.0.0.1:5062/ 이다. 서버를 유지한 채 다른 터미널에서 다음 명령으로 브라우저 검증을 실행한다.

```sh
node evaluation/discovery_cases/aa/preflight.mjs
```

- 원본 HTML과 스크립트를 `artifacts/discovery/aa`에 보관한다. 파일명과 내용의 SHA-256을 버전별로 확인하며 기존 파일을 덮어쓰지 않는다.
- 1280 × 800의 새 Chromium 세션에서 공개된 게스트 기능을 사용한다. 검사 중에는 외부 요청을 차단한다. 계정과 인증 정보, 금융 데이터 입력이 필요 없다.
- `preflight.mjs`는 중간 상태와 최종 결과를 확인한 뒤 최초 기록을 `artifacts/discovery/aa/preflight.json`에 저장한다. 다시 실행하면 기준 기록과 비교한다. 이 검증용 경로와 판정은 에이전트에게 전달하지 않는다.
