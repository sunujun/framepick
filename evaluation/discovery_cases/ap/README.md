# 그룹 ap · 대화상자와 탐색 패널

공개 저장소 10곳에서 유지보수자가 UI 동작을 고친 커밋과 단일 부모 커밋을 가져왔다. 각 쌍의 화면 크기, 목적, 클릭 대상과 키 입력 순서는 같다. 원본 HTML·CSS·JavaScript와 필요한 정적 자산을 사용하며, 별도의 결함이나 동작을 삽입하지 않는다. 아래 링크에서 패치와 직전 버전을 확인할 수 있다.

| 프로젝트 | 수정 전 | 수정 후 | 확인한 동작 |
| --- | --- | --- | --- |
| [時代華語](https://github.com/ziafu000/taiwan-chinese-book1) | [9a9d778](https://github.com/ziafu000/taiwan-chinese-book1/tree/9a9d778089d3c4757bc60cba39a85530ec2f6751) | [427b9e6](https://github.com/ziafu000/taiwan-chinese-book1/commit/427b9e693d630cde82f8376c2feeed9235692c66) | 동기화 설정창 닫은 후 버튼으로 복귀 |
| [Media Manager](https://github.com/Teichoui/staging-manager) | [5e3d4c5](https://github.com/Teichoui/staging-manager/tree/5e3d4c530743fa7188e4001f52701592ea4b6da9) | [0c67955](https://github.com/Teichoui/staging-manager/commit/0c67955bbeaa020183e96e8c998bcc599f10a44d) | 설정에서 첫 경로 선택창 열고 닫기 |
| [Eric Zunkley](https://github.com/ericdoesit/website) | [19592ac](https://github.com/ericdoesit/website/tree/19592ac34a920663ac97be64836a4622aeb14796) | [c60ae14](https://github.com/ericdoesit/website/commit/c60ae14573193eba0e12d3cd4a109d3977a7d3d9) | 문의창의 이름 입력란으로 이동 |
| [Clarity Desk](https://github.com/SanghpalBhakte/Clarity-Desk) | [2795c88](https://github.com/SanghpalBhakte/Clarity-Desk/tree/2795c8836455a1066fa6755f719d105c5f243741) | [4ef077e](https://github.com/SanghpalBhakte/Clarity-Desk/commit/4ef077ee2b540d71dd2d97977f923b948ab06b70) | 시작 안내창 마지막 버튼에서 첫 버튼으로 순환 |
| [DiccioPeques](https://github.com/NSorribas/Dicciopeques) | [44e79db](https://github.com/NSorribas/Dicciopeques/tree/44e79db6a65453f695adb879d9ecbaa7da38b19f) | [0f0c338](https://github.com/NSorribas/Dicciopeques/commit/0f0c338e2f7b28ccf39949b5a721bf5cbfba76a5) | 빠른 실행 도구의 즐겨찾기로 이동 |
| [Renoverse](https://github.com/renoverseai/renoverse-marketing-site) | [0539c48](https://github.com/renoverseai/renoverse-marketing-site/tree/0539c4884f61a67989dee8dce9b9c34b1fd1b8f4) | [253878d](https://github.com/renoverseai/renoverse-marketing-site/commit/253878d11f405653eafff9a1386d6a5612cf4324) | 첫 탐색 링크에서 패널 안의 마지막 링크로 이동 |
| [neumACt R&I](https://github.com/Baraka124/neumaC-research-innovation) | [80a5f0a](https://github.com/Baraka124/neumaC-research-innovation/tree/80a5f0aa57beb26fe136410aaa0a2eee9a4baf47) | [9badff3](https://github.com/Baraka124/neumaC-research-innovation/commit/9badff3346537f169051f1d3a24a5ce757ab8f02) | 메뉴 링크에서 닫고 탐색 버튼으로 복귀 |
| [Nisa Alkan](https://github.com/doreblau-blip/nisa-portfolio) | [23704ff](https://github.com/doreblau-blip/nisa-portfolio/tree/23704ffd34532bd799fc7fb1f0a4561434c28f4d) | [40bbca6](https://github.com/doreblau-blip/nisa-portfolio/commit/40bbca6d8be00c4eaf95bd355a0356ecbe8468cb) | 전체 화면 탐색 패널 닫기 |
| [Salvador Garibay Media](https://github.com/Artestry/salvadorgaribaymedia-site-pages) | [0544163](https://github.com/Artestry/salvadorgaribaymedia-site-pages/tree/0544163fe435e7d54bec8991fd0e11b99c9bffea) | [e040ef8](https://github.com/Artestry/salvadorgaribaymedia-site-pages/commit/e040ef8dac7d5dd2e72dc517659ae51b8e117bd7) | 작업 링크로 이동 후 메뉴 닫고 버튼으로 복귀 |
| [Kenneth Torcuator](https://github.com/daikendy/Engineering-Portfolio) | [55f8680](https://github.com/daikendy/Engineering-Portfolio/tree/55f86807f2ee52df71e131d75d816fe8e93c41fc) | [e718b0e](https://github.com/daikendy/Engineering-Portfolio/commit/e718b0e829952f39365e90c29e430877b02ebc65) | 모바일 포트폴리오의 메뉴 닫기 |

## 독립 재현

Framepick 루트에서 실행한다. [스냅숏 목록](snapshots.json)에 기록된 파일만 가져오고 디렉터리별 SHA-256을 비교한다. 서버는 127.0.0.1의 5460–5479 포트에서만 실행한다.

```sh
python3 evaluation/discovery_cases/ap/demo.py prepare
python3 evaluation/discovery_cases/ap/demo.py check
python3 evaluation/discovery_cases/ap/demo.py serve
```

다른 터미널에서 Playwright와 Chromium으로 독립 검사를 실행한다. 20개 버전의 조작 이력과 최종 판정을 [기준 결과](preflight.json)와 대조한다.

```sh
node evaluation/discovery_cases/ap/preflight.mjs
node evaluation/discovery_cases/ap/preflight.mjs
```

## 검증 기준과 범위

- [기준 판정기](oracle.mjs)는 작업 대상 패널과 그 안의 중간 포커스를 확인한다. 닫기, 닫은 후 포커스 복귀, 패널 안의 특정 요소에 포커스 이동을 구분한다. 같은 화면의 다른 패널이나 비슷한 이름의 요소로는 성공할 수 없다.
- Clarity Desk는 시작 안내가 열린 상태에서 마지막 버튼으로 이동한 뒤 Tab을 눌러 첫 버튼으로 이어지는지 확인한다.
- Media Manager는 설정에서 첫 번째 Browse 버튼으로 경로 선택창을 열고 Escape로 닫는다. 실제 경로를 조회하거나 설정을 저장하지 않는다. 동기화, 문의, 프로필 작성도 입력이나 제출 없이 화면 조작만 검사한다.
- 각 버전은 새로운 Chromium 컨텍스트에서 시작한다. 같은 로컬 출처의 GET만 허용하며 웹소켓과 서비스 워커를 차단한다. 외부 폰트·이미지, 서버 응답 및 실제 모바일 기기에서의 동작은 평가하지 않는다.
- 신규 여부는 기존 Framepick 검증 목록과 로컬 사용 이력을 기준으로 확인한다. 공개 저장소가 기반 모델 학습에 포함됐는지는 확인할 수 없다.
