# focus-trap 공개 데모 검증

[focus-trap](https://github.com/focus-trap/focus-trap)의 [수정 전 커밋](https://github.com/focus-trap/focus-trap/tree/cff561c588a20c3514b8dfacf53b44eb9c25f87d/demo)과 [수정 커밋](https://github.com/focus-trap/focus-trap/commit/1baf62e20f18370f3852e7f0b636052aa91063e7)을 비교합니다. 두 버전의 공식 데모는 동일합니다. 키보드로 역방향 이동할 때 컨테이너에 포커스가 남는 문제를 재현하고, 순방향 이동은 정상 대조군으로 확인합니다.

Python 3.10 이상과 Node.js, npm이 필요합니다. 저장소 루트에서 실행하세요.

```sh
python3 evaluation/journey_cases/d/demo.py prepare
python3 evaluation/journey_cases/d/demo.py check
python3 evaluation/journey_cases/d/demo.py serve
```

- `prepare`는 GitHub에서 필요한 소스만 내려받고 esbuild 0.25.5와 tabbable 5.2.0으로 번들링합니다. 결과는 `artifacts/journeys/d`에 저장합니다. 기존 파일이 다르면 덮어쓰지 않고 중단합니다.
- `check`는 네트워크 없이 두 데모의 파일 해시와 시나리오, 판정 코드를 대조합니다.
- `serve`는 [수정 전](http://127.0.0.1:4763/#demo-ifc)과 [수정 후](http://127.0.0.1:4764/#demo-ifc) 데모를 엽니다. Ctrl+C로 종료합니다.

`cases.json`에는 사용자 요청과 기준 경로가 있습니다. `oracle.mjs`는 각 경로를 실행한 뒤 실제로 포커스된 요소를 판정합니다. 이 명령들은 모델 추론을 실행하지 않습니다.

공식 데모와 라이브러리는 [MIT 라이선스](https://github.com/focus-trap/focus-trap/blob/1baf62e20f18370f3852e7f0b636052aa91063e7/LICENSE)로 배포됩니다. Copyright (c) 2015-2016 David Clark. 각 데모에 원본 LICENSE를 포함합니다.
