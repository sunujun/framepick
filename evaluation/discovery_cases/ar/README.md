# 목록 필터 동작 검증

공개 웹 프로젝트 11곳에서 필터 관련 수정 커밋과 바로 앞의 단일 부모 커밋을 한 쌍씩 선정했다. 기존 Framepick 탐색 평가의 저장소명과 커밋을 제외하고, 같은 조작에서 부모 버전의 결함과 수정 버전의 정상 동작이 모두 재현된 사례를 사용한다.

| 프로젝트 | 수정 전 | 수정 후 | 포트 | 확인할 동작 |
| --- | --- | --- | --- | --- |
| [Zyekh Web Tools](https://github.com/zyekhabdul/zyekh.com) | [b222de5](https://github.com/zyekhabdul/zyekh.com/tree/b222de50acbc9f2224b7dd33aa8df946356247e3) | [b539e68](https://github.com/zyekhabdul/zyekh.com/commit/b539e68c7e31a614b17b693ec92eee308c2b8e5a) | 5530 · 5531 | 개발 도구 필터로 다른 분류 숨기기 |
| [Six HQ](https://github.com/sixbythree/resources) | [c4e3676](https://github.com/sixbythree/resources/tree/c4e36761f8520ddb70142fcdfb4cabfc43a91ff2) | [5fcfc3c](https://github.com/sixbythree/resources/commit/5fcfc3c12557701f4690ddabbdaf229408c61a94) | 5532 · 5533 | 스크롤 효과만 표시 |
| [PromptCraft IO](https://github.com/yuubae215/utility-tools) | [3cb8cc1](https://github.com/yuubae215/utility-tools/tree/3cb8cc1cdf83774c2bc5d1862a8d9aec00c88c2d) | [7d65878](https://github.com/yuubae215/utility-tools/commit/7d658783b04e67abf75503ac7b28e2e19cf07b7c) | 5534 · 5535 | 검색어와 도구 분류를 동시에 적용 |
| [YCS Fuse Beads](https://github.com/carolineyang095-code/ycs-beads-converter) | [231b492](https://github.com/carolineyang095-code/ycs-beads-converter/tree/231b49246d1d478255f5ea7d88892c2bc5b7cf8a) | [061aae4](https://github.com/carolineyang095-code/ycs-beads-converter/commit/061aae4a1afe1af94e743920b491c7e3b72bf56e) | 5536 · 5537 | 캐릭터 분류에서 오리 도안 찾기 |
| [Waffle Stats](https://github.com/JosiahSiegel/waffle-house-menu) | [b468ac6](https://github.com/JosiahSiegel/waffle-house-menu/tree/b468ac6a15c3870ccbad940084684a49a9fe4747) | [9e45e77](https://github.com/JosiahSiegel/waffle-house-menu/commit/9e45e771b85bdfbb7a80bdf8a8c730f7dfcddc0b) | 5538 · 5539 | 오믈렛 목록에서 빈 카드 숨기기 |
| [BMX Parts Depot](https://github.com/joe-mission/bmxpartsdepot.com) | [6f989eb](https://github.com/joe-mission/bmxpartsdepot.com/tree/6f989eb36923d5af4992d2efd3f57aded85d292a) | [fe3f708](https://github.com/joe-mission/bmxpartsdepot.com/commit/fe3f7083400476c71f255e94b59feb7d5448a119) | 5540 · 5541 | 가이드와 용어 사전을 동시에 필터링 |
| [Spaatz Study](https://github.com/mshayev92/spaatz-aerospace) | [2867cf8](https://github.com/mshayev92/spaatz-aerospace/tree/2867cf866da1fa891188632abb303cdf0d77f8d2) | [63f6299](https://github.com/mshayev92/spaatz-aerospace/commit/63f62993ee710f328271d10040b4be4c5d406cfd) | 5542 · 5543 | 검색으로 학습 카드 목록 필터링 |
| [자산 파일럿](https://github.com/Acorn00002/FinCalc) | [7db255b](https://github.com/Acorn00002/FinCalc/tree/7db255b5fdd768919b63ee15a947bad821d18ea5) | [02fcf1e](https://github.com/Acorn00002/FinCalc/commit/02fcf1e678a8c71b219769c0ef584dfb90901c7b) | 5544 · 5545 | 대출·신용 분류의 글만 표시 |
| [세계 주요 뉴스](https://github.com/choisynkyu-ctrl/world-news) | [72e12e5](https://github.com/choisynkyu-ctrl/world-news/tree/72e12e5acfe6216c2b262b2931ff4d12408c3bac) | [5828738](https://github.com/choisynkyu-ctrl/world-news/commit/5828738f1d7eb23366160a44c99802a049c90b9a) | 5546 · 5547 | 정치·외교 기사만 표시 |
| [Poza Szumem](https://github.com/przebindakamil/poza-szumem) | [ffac6fe](https://github.com/przebindakamil/poza-szumem/tree/ffac6fe4af9886153cdef4c11f4cba4b21fc8dc3) | [5af5c5d](https://github.com/przebindakamil/poza-szumem/commit/5af5c5dfb88704316092aacf04f5dc61415a703f) | 5548 · 5549 | 분류 목록에서 AI 기술 기사만 남기기 |
| [Mortify IT Solutions](https://github.com/cmortlock81/mortify.co.uk) | [c13f5cb](https://github.com/cmortlock81/mortify.co.uk/tree/c13f5cbd566373b48e62c5652e09d2564419817a) | [51551f3](https://github.com/cmortlock81/mortify.co.uk/commit/51551f30749836e057ab6cce65c8ce076d47cfb0) | 5550 · 5551 | 소프트웨어 분류의 글만 표시 |

## 판정 기준

- 8건은 클릭만으로 필터를 바꾼다. PromptCraft IO는 검색어를 입력한 뒤 분류를 선택한다. BMX Parts Depot와 Spaatz Study는 검색어로 목록을 좁힌다.
- 각 쌍에서 시작 경로, 화면 크기, 검사 목표, 클릭 대상, 입력값과 순서를 동일하게 유지했다. 검사 대상은 버튼 선택 표시가 아니라 실제 결과 목록이다. 필터를 적용한 뒤에도 스크롤로 볼 수 있는 항목은 집계한다. CSS가 HTML의 숨김 속성보다 우선할 수 있으므로 요소의 표시 상태와 실제 레이아웃 영역을 함께 확인한다.
- Zyekh의 이전 버전은 클릭 시 분류 처리 함수 호출이 실패해 다른 분류의 도구 22개가 남는다. Six HQ와 자산 파일럿 등은 필터가 숨기도록 지정한 카드가 여전히 화면에 그려진다. YCS는 도안의 분류값이 잘못돼 캐릭터를 선택해도 해당 도안이 사라진다.
- Waffle Stats에서는 열려 있는 오믈렛 섹션에서 빈 카드 네 개가 남는지 확인한다. 이 검사는 목록 표시 동작에 한정된다.
- PromptCraft IO는 입력값과 선택한 분류가 모두 유지되고 도구 카드가 화면에서 모두 사라져야 통과한다. BMX는 용어 사전과 가이드 목록을 각각 검사한다. Spaatz Study는 검색된 카드 개수와 대표 카드의 제목을 확인한다.
- [cases.json](cases.json)의 기준 경로와 [판정 함수](oracle.mjs)는 평가용이다. [preflight.json](preflight.json)은 버전별 기준 조작 및 판정 기록이며 제품의 탐지 성능 수치와는 구분된다.

## 재현

저장소 루트에서 Python 3.10 이상과 프로젝트에 설치한 Playwright 및 Chromium으로 실행한다.

```sh
(cd evaluation/discovery_cases/ar && shasum -a 256 -c SHA256SUMS)
python3 evaluation/discovery_cases/ar/demo.py prepare
python3 evaluation/discovery_cases/ar/demo.py check
python3 evaluation/discovery_cases/ar/demo.py serve
```

다른 터미널에서 아래 명령을 실행한다. 검사할 때마다 초기화한 브라우저 컨텍스트에서 22개 화면을 순서대로 재생하고 기준 기록과 대조한다.

```sh
node evaluation/discovery_cases/ar/preflight.mjs
node evaluation/discovery_cases/ar/preflight.mjs
```

준비 단계에서는 없는 커밋만 GitHub에서 내려받고 원본 압축 파일의 정적 자산을 `artifacts/generalization/ar/pinned/`에 보관한다. 파일 경로와 내용을 [SHA-256 목록](snapshots.json)에 맞춰 검증한다. Six HQ의 배포 경로는 저장소의 `site/` 아래에서 시작한다. 원본 HTML, CSS, 스크립트와 데이터에 변경을 가하지 않았다.

모든 조작은 1280 × 868 Chromium에서 실행한다. 브라우저의 다른 출처 연결, 웹소켓, 서비스 워커와 제출 요청을 차단한다. 실제 서비스의 서버 연동, 외부 글꼴과 미디어, 모바일 환경은 재현 범위에서 제외했다. 과거의 실제 수정 내역을 확인할 수 있는 표본이며 일부 결함의 원인은 서로 비슷하다. 신규 여부는 기존 Framepick 평가 목록을 기준으로 판단했다. 기반 모델 사전 학습 데이터와의 중복은 알 수 없다.
