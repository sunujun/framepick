# 그룹 x · 일정 공유와 후기 작성

두 공개 서비스에서 대화상자 동작을 수정한 커밋과 그 직전 첫 번째 부모 커밋을 사용한다. 각 서비스에서 수정 대상과 정상 대조 동작을 두 버전에 똑같이 적용한다.

| 서비스와 원본 | 수정 전 로컬 주소 | 수정 후 로컬 주소 |
|---|---|---|
| [Alliance Train Schedule](https://github.com/Vladkarok/train-conductor-lw/commit/42e31548d9d773d33bfbad9a462a281522368a83) | http://127.0.0.1:5030/ | http://127.0.0.1:5032/ |
| [Party Tales](https://github.com/grigoat/party-tales/commit/d128a49169d8397ea36d0946e927d657ef300fab) | http://127.0.0.1:5034/#testimonials | http://127.0.0.1:5036/#testimonials |

저장소 루트에서 다음 순서로 실행한다. 서버는 마지막 명령을 실행한 터미널에서 Ctrl+C로 종료한다.

```sh
python3 evaluation/discovery_cases/x/demo.py prepare
python3 evaluation/discovery_cases/x/demo.py check
python3 evaluation/discovery_cases/x/demo.py serve
```

`prepare`는 각 페이지에 필요한 원본 정적 파일을 GitHub에서 가져와 `artifacts/discovery/x`에 보관한다. 상대 경로와 파일 내용으로 SHA-256을 계산해 대조하며 기존 파일이 다르면 덮어쓰지 않고 중단한다. `check`와 `serve`는 로컬 파일만 사용한다.

브라우저를 새 세션으로 열어 1280 × 800에서 확인한다. Party Tales는 원본의 독일어 표기를 유지한다. 브라우저 평가 시 외부 요청을 차단하며 일정 공유 링크 발급, 후기 전송, 외부 이미지나 글꼴 로딩은 평가에서 제외한다. 동작 목표는 영어로 제공한다. 기준 경로와 판정은 검증 전용이며 에이전트 입력에서 제외한다.

동시에 브라우저 세 개를 여는 검증 환경에서는 정적 파일 요청이 한꺼번에 들어온다. 이를 처리하도록 로컬 서버가 연결 대기열 256개와 HTTP/1.1 연결 재사용을 지원한다. 이 설정은 검증용 서버에만 적용한다.
