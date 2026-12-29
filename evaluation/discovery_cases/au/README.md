# 그룹 au · 로컬 데이터 변경과 화면 반영

이전 UI 탐색 평가에서 쓰지 않은 공개 프로젝트 5개를 골랐습니다. 각 수정 커밋의 유일한 직전 부모와 수정본에 같은 1280×800 화면 크기, 시작 위치, 조작, 검증 조건을 적용했습니다. GitHub의 커밋 정보로 부모 관계를 확인하고, 원본 파일 64개를 커밋별로 바이트 단위 대조했습니다.

| 프로젝트 | 수정 전 | 수정 후 | 확인한 동작 |
| --- | --- | --- | --- |
| [Shopify SEO Checklist](https://github.com/kaisdavis/seo-checklist) | [426be98](https://github.com/kaisdavis/seo-checklist/tree/426be98f9d977935b9795a925109f2fdad673fc0) | [eb1261e](https://github.com/kaisdavis/seo-checklist/commit/eb1261e098d7434ceda7b4f295584da24f4490f2) | 체크박스 두 개를 선택한 후 전체 진척도 갱신 |
| [LuxeScents & Time](https://github.com/semera01/semera) | [8da4d10](https://github.com/semera01/semera/tree/8da4d10870499de88c4c1c30d73a95ac6a1e7fa0) | [8daf375](https://github.com/semera01/semera/commit/8daf375eebe67849f01083455adbc18f32718b12) | 같은 향수를 두 번 담은 뒤 실제 수량과 표시 일치 |
| [Zarek](https://github.com/brenonevesgit01/zarek) | [023fec2](https://github.com/brenonevesgit01/zarek/tree/023fec22fa77686b20ac1a7f14278c009dc1c354) | [2e12a10](https://github.com/brenonevesgit01/zarek/commit/2e12a102f9a95dc985d805c20f31c10cb9bc6300) | 추천 상품 담기와 장바구니 화면 전환 |
| [StreetStore](https://github.com/Lenovo452718/website) | [a3bbc6e](https://github.com/Lenovo452718/website/tree/a3bbc6eba0a790642f7cdb464bcf5329dc20eb63) | [7b5e6ba](https://github.com/Lenovo452718/website/commit/7b5e6ba563ee44d2bb1964dd0ba4eef61e9453b5) | 상품 상세로 이동하지 않고 관심 상품 표시 |
| [Solar Cart](https://github.com/hadi1452/solar-cart) | [8482ac7](https://github.com/hadi1452/solar-cart/tree/8482ac7a4485cc772e46231715343cfcf1cd462d) | [8f8e9ba](https://github.com/hadi1452/solar-cart/commit/8f8e9ba140bca8ab1754c9fc2e049c7f04448d3e) | 직접 입력한 수량의 상한을 장바구니에 반영 |

## 독립 검증 기준

- 체크리스트는 두 항목의 체크 상태와 저장값을 확인한 후 전체 진행 표시가 35개 중 2개, 6%인지 확인합니다.
- 향수 두 개를 담은 경우 저장소에는 두 버전 모두 같은 상품 두 개가 있습니다. 실제 저장 수량과 헤더의 수량을 대조합니다.
- 선글라스 한 개를 담으면 장바구니 화면으로 이동하고 저장된 상품과 화면에 나온 상품, 수량이 일치해야 합니다.
- 데님 상품의 하트는 클릭한 화면에서 선택돼야 합니다. 이 사례는 화면 안에서의 상태 변경을 확인하며 새로고침 후 보존 여부는 검사하지 않습니다.
- 태양광 패널 수량에 100을 직접 입력하면 저장된 수량과 장바구니의 상품 수량, 상단 배지 모두 최댓값 99로 제한되어야 합니다.

[검사 목표와 재현 절차](cases.json), [독립 검증 코드](oracle.mjs), [반복 실행 기록](preflight.json)에서 사례별 판정 근거를 확인할 수 있습니다. 각 실행은 별도 브라우저 컨텍스트에서 시작하며 외부 요청과 POST를 차단합니다. 실제 주문이나 결제는 수행하지 않습니다. 이 검사는 자동 탐색 성능을 측정하기 전 정답과 재현성을 확인하는 절차입니다.

## 로컬 재현 방법

Framepick 루트에서 실행하세요. `prepare`는 [목록](snapshots.json)에 있는 원본을 `artifacts/generalization/au/sites`에 저장합니다. 기존 복사본과 SHA-256이 일치하지 않으면 중단합니다. 동작에 필요한 HTML, CSS, JavaScript와 일부 이미지로 구성했으며 원격 이미지, 글꼴 및 외부 서비스에 의존하는 기능은 검사하지 않습니다.

```sh
python3 evaluation/discovery_cases/au/demo.py prepare
python3 evaluation/discovery_cases/au/demo.py check
python3 evaluation/discovery_cases/au/demo.py serve
```

서버는 127.0.0.1의 5608–5617 포트에서 실행됩니다. 새 터미널에서 Playwright와 Chromium으로 독립 검증을 반복하세요. 조작 순서나 판정이 기록과 다르면 검사가 실패합니다.

```sh
node evaluation/discovery_cases/au/preflight.mjs
```
