# bylx.dev 키보드 접근성 검증

[프로젝트 원본](https://github.com/alinelx/bylx)의 [수정 전 커밋](https://github.com/alinelx/bylx/commit/b4e5dfd4c6a0d9eba9fb441e126ee836e3dd9b46)과 [접근성 수정 커밋](https://github.com/alinelx/bylx/commit/63667bc279045d2a8e489f03e5e20223848c4f92)을 사용합니다.

| 확인 대상 | 수정 전 | 수정 후 |
| --- | --- | --- |
| 업무 자동화 프로젝트의 상세 창을 Escape로 닫은 뒤 포커스 | 열었던 카드로 돌아오지 않음 | 열었던 카드로 돌아옴 |
| 문의 창을 Escape로 닫는 동작 | 닫힘 | 닫힘 |

창이 닫혀도 원래 위치로 키보드 포커스가 돌아오지 않을 수 있습니다. 첫 사례에서는 창의 가시성과 실제 활성 요소를 함께 확인합니다. 두 번째 사례는 창을 닫는 기능 자체를 확인하는 정상 대조군입니다. 입력이나 폼 전송은 하지 않습니다.

## 실행 방법

Python 3.10 이상, Git과 tar가 필요합니다. 저장소 루트에서 다음 명령을 실행합니다.

```sh
python3 evaluation/discovery_cases/j/demo.py prepare
python3 evaluation/discovery_cases/j/demo.py check
python3 evaluation/discovery_cases/j/demo.py serve
```

최초 준비 단계에서 GitHub의 원본 HTML, CSS, JavaScript와 관련 시각 자료를 받아 SHA-256으로 대조합니다. 기존 파일이 다르면 덮어쓰지 않고 중단합니다. 별도 배경 오디오 파일은 포함하지 않으며 재생 기능을 검증하지 않습니다. 준비된 파일은 `artifacts/discovery/j`에 있습니다.

`check`는 네트워크 없이 검사합니다. `serve`로 [수정 전](http://127.0.0.1:4924/#projects)과 [수정 후](http://127.0.0.1:4926/#projects) 화면을 열 수 있습니다. 종료하려면 Ctrl+C를 누르세요. `cases.json`에 영문 목표와 별도 기준 경로가 있고 `oracle.mjs`가 최종 화면을 판정합니다.
