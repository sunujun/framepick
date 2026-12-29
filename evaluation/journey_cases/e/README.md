# QR Snapper 로컬 평가

Paul Kinlan의 [QR Snapper](https://github.com/PaulKinlan/qrcode)에서 [수정 전](https://github.com/PaulKinlan/qrcode/tree/1a2e2f03dc4ffa29cf6584a0b27578e89ade4199)과 [수정 후](https://github.com/PaulKinlan/qrcode/commit/f418e127452732d823a23c398eea94708c264e3e) 코드를 그대로 빌드한다. 원본 [Apache 2.0 라이선스](https://github.com/PaulKinlan/qrcode/blob/f418e127452732d823a23c398eea94708c264e3e/LICENSE)는 각 빌드 옆에 보관한다.

저장소 루트에서 실행한다. Python 3.10 이상이 필요하며 최초 평가에는 Node.js 22.13.1과 npm 10.9.2를 사용했다.

```sh
python3 evaluation/journey_cases/e/demo.py prepare
python3 evaluation/journey_cases/e/demo.py check
python3 evaluation/journey_cases/e/demo.py serve
```

- `prepare`는 GitHub와 npm에서 필요한 파일을 받아 `artifacts/journeys/e`에 누락된 버전과 평가 파일만 추가한다. 기존 파일이 다르거나 버전 폴더가 불완전하면 해당 폴더를 덮어쓰지 않고 중단한다.
- `check`는 네트워크 접속과 빌드 없이 평가 파일을 원본과 대조하고 두 배포 폴더의 SHA-256을 검증한다.
- `serve`는 같은 검증 후 수정 전후 사이트를 각각 `127.0.0.1:4765`, `127.0.0.1:4766`에서 실행한다. 카메라, 마이크, 위치 권한은 차단한다. 평가 중에는 터미널을 열어 두고 종료할 때 Ctrl+C를 누른다.
