# 새 사이트 두 곳에서 확인한 모바일 내비게이션 동작

원본 사이트의 공개 수정 커밋과 그 직전 커밋을 내려받아 비교한다. 이 폴더에는 평가 자료와 재현 스크립트만 들어 있다. 각 저장소의 사이트 파일은 수정하지 않고 `artifacts/discovery/f`에 보관한다.

| 공개 프로젝트 | 수정 전 | 수정 후 | 로컬 포트 |
|---|---|---|---|
| [ANC 2B01](https://github.com/defrank1/anc-2b01-site) | [02c0dee](https://github.com/defrank1/anc-2b01-site/tree/02c0deee49e4dc9edfdb7d979db5475fb3289a73) | [f6e95cc](https://github.com/defrank1/anc-2b01-site/commit/f6e95cc00b67c87a68eb46e53104e769a5cdb4ad) | 4810 → 4812 |
| [Hillard Electric](https://github.com/AnthonyG2001/Hillard-Electric-Redesign) | [5db1c4d](https://github.com/AnthonyG2001/Hillard-Electric-Redesign/tree/5db1c4d40a7592c5f1dd5c731819762b24c63988) | [a7e0e2e](https://github.com/AnthonyG2001/Hillard-Electric-Redesign/commit/a7e0e2ef7f2e480e140efbb84fffcd7b9106fa40) | 4814 → 4820 |

기존 평가 자료와 로컬 사이트 비교 및 QA 기록의 CSV, JSON, JSONL, Markdown에서 저장소 이름과 커밋 ID를 검색해 중복을 확인했다. 모델의 사전 학습 데이터에 포함됐는지는 알 수 없다.

## 실행

Python 3.10 이상으로 Framepick 루트에서 실행한다. 최초 준비에는 GitHub 접속이 필요하다.

```sh
python3 evaluation/discovery_cases/f/demo.py prepare
python3 evaluation/discovery_cases/f/demo.py check
python3 evaluation/discovery_cases/f/demo.py serve
```

`prepare`는 없는 버전과 평가 파일만 추가한다. `check`는 평가 파일 원문과 각 버전의 상대 경로와 파일 내용으로 계산한 SHA-256을 확인한다. 기존 데이터가 다르면 중단한다. `serve`는 검증 후 127.0.0.1에만 서버를 연다.

Playwright와 Chromium을 설치한 뒤 다른 터미널에서 다음 명령을 실행한다.

```sh
node evaluation/discovery_cases/f/preflight.mjs
```

모바일 화면 크기는 390 × 844다. 외부 요청을 차단하고 뉴스 페이지 이동, 같은 문서의 섹션 이동과 키보드 탐색만 확인한다. 각 단계에서 조작 대상을 확인하고 메뉴가 열린 것을 확인한 후 최종 상태를 기록한다. 마지막에 `preflight.json`과 대조한다.

## 판정 기준

- ANC 2B01에서는 수정 전 Escape를 눌러도 메뉴가 접히지 않았다. 수정 후 메뉴가 접히고 여는 버튼에 초점이 있었다. 별도 뉴스 페이지로 이동한 뒤에는 두 버전 모두 메뉴가 접혀 있었다.
- Hillard Electric에서는 메뉴를 연 직후 Shift+Tab을 눌렀을 때 수정 전에는 마지막 항목으로 초점이 돌아가지 않았다. 수정 후에는 마지막 링크에 초점이 있었다. 서비스 소개를 선택하면 두 버전 모두 메뉴가 접혔다.
- Hillard Electric은 접힌 메뉴를 화면 위쪽으로 이동시킨다. 하단 링크의 여백 일부가 화면 경계와 겹친다. 판정 시 링크 중심이 화면에 있고 실제로 누를 수 있는지와 버튼의 확장 상태를 함께 본다. 여백의 시각적 완성도는 별도로 평가하지 않는다.

두 과제씩 두 버전을 확인한 총 8건에서 결함 2건과 정상 6건이 기준이다. 이 수치는 브라우저로 정답을 확인한 결과이며 모델 측정치는 별도로 산출한다.
