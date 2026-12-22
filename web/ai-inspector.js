// Highlight exactly one matching OCR box. A match verifies the quoted text,
// not the model's interpretation of what the UI does.
const normalize = (value) => value.trim().replace(/\s+/gu, " ");
export function attachEvidence(viewer, getScreen) {
  viewer.addEventListener(
    "toggle",
    (event) => {
      const details = event.target;
      if (!details.matches(".ai-findings details")) return;
      details.querySelectorAll(".vl-evidence").forEach((text) => {
        const existing = text.querySelector("button");
        if (!details.open) {
          if (existing?.getAttribute("aria-pressed") === "true")
            existing.click();
          return;
        }
        if (existing) return;
        const matches = (getScreen()?.report?.regions || []).filter(
          (r) => normalize(text.textContent) === normalize(r.text),
        );
        if (matches.length !== 1) return;
        const region = matches[0];
        const b = document.createElement("button");
        b.type = "button";
        b.className = "sub";
        b.textContent = "원본에서 보기";
        b.setAttribute("aria-pressed", "false");
        text.append(b);
        b.onclick = () => {
          const show = b.getAttribute("aria-pressed") !== "true";
          viewer.querySelector(".vl-pin")?.remove();
          for (const other of viewer.querySelectorAll(".vl-evidence button")) {
            other.setAttribute("aria-pressed", "false");
            other.textContent = "원본에서 보기";
          }
          if (!show) return;
          b.setAttribute("aria-pressed", "true");
          b.textContent = "표시 끄기";
          const mark = document.createElement("span");
          mark.className = "vl-pin";
          mark.setAttribute("aria-hidden", "true");
          Object.assign(mark.style, {
            left: 100 * region.x + "%",
            top: 100 * region.y + "%",
            width: 100 * region.w + "%",
            height: 100 * region.h + "%",
          });
          viewer.querySelector("#art").append(mark);
          mark.scrollIntoView({
            block: "center",
            inline: "center",
            behavior: "instant",
          });
        };
      });
    },
    true,
  );
}

const number = (n) => n.toLocaleString("ko-KR");
const fraction = (a, n) =>
  n ? Math.round((100 * a) / n) + "% (" + a + "/" + n + ")" : "평가 전";
export async function aiReport(host, api, getScreen) {
  let data;
  try {
    data = await api("/api/ai/report");
  } catch {
    if (!host.isConnected) return;
    host.innerHTML =
      '<h2>AI 분석 비교</h2><button type="button" class="sub">다시 불러오기</button>';
    host.querySelector("button").onclick = () => aiReport(host, api);
    return;
  }
  if (!host.isConnected) return;
  if (!data.overview.screens && !data.usability.screens) {
    host.innerHTML =
      "<h2>AI 분석 비교</h2><p>화면을 열고 AI 분석을 실행하면 두 관점의 결과와 검토한 유형의 일치율을 비교할 수 있습니다.</p>";
    return;
  }
  host.innerHTML =
    '<div class="vl-heading"><h2>AI 분석 비교</h2><label><input type="checkbox"> 같은 조건만 · ' +
    data.paired.screens +
    '개</label></div><div class="vl-compare"></div><details><summary>평가 기준</summary><p>화면별로 각 관점에서 마지막으로 성공한 한 건을 집계합니다. 같은 조건만 선택하면 동일한 화면, 모델, 프롬프트 버전, 분석 방식, OCR 자료, 검토 초점으로 두 분석을 마친 결과를 비교합니다. 자동 재검토는 한 번만 분석한 경우도 같은 방식에 포함됩니다.</p><p>유형은 직접 남긴 최근 정답을 먼저 사용하고, 없으면 검토 완료한 분류와 비교합니다. 도움 여부는 의견을 남긴 결과에서만 계산합니다. 입력에는 이미지와 지시문이 포함됩니다. 토큰은 로컬 처리량이며, 재시도를 포함한 누적 사용량과 다릅니다.</p></details>';
  if (data.disagreements?.length) {
    const review = document.createElement("details");
    review.className = "ai-disagreements";
    const summary = document.createElement("summary");
    summary.textContent =
      "두 관점의 분류가 다른 화면 · " + data.disagreements.length + "개";
    review.append(summary);
    for (const row of data.disagreements) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "sub";
      button.dataset.do = "ai-view:" + row.screen;
      const title = document.createElement("strong");
      title.textContent =
        getScreen?.(row.screen)?.title || "화면 " + row.screen;
      const choices = document.createElement("span");
      choices.textContent =
        "화면 구성 · " + row.overview + " / 사용 흐름 · " + row.usability;
      button.append(title, choices);
      review.append(button);
    }
    host.querySelector(".vl-compare").after(review);
  }
  const paired = host.querySelector("input");
  paired.onchange = () => {
    const set = paired.checked ? data.paired : data;
    const tile = (heading, d) => `<section><h3>${heading} <small>${number(
      d.screens,
    )}개 화면</small></h3>
      <dl><dt>유형 일치율</dt><dd>${fraction(d.correct, d.reviewed)}</dd>
      <dt>도움이 됨</dt><dd>${fraction(d.helpful, d.votes)}</dd>
      <dt>분석 시간 중앙값</dt><dd>${
        d.median_ms == null ? "—" : (d.median_ms / 1000).toFixed(1) + "초"
      }</dd>
      <dt>입력 / 출력 토큰</dt><dd>${number(d.input_tokens)} / ${number(
        d.output_tokens,
      )}</dd></dl></section>`;
    host.querySelector(".vl-compare").innerHTML =
      paired.checked && !data.paired.screens
        ? "<p>같은 화면과 검토 초점으로 화면 구성과 사용 흐름을 각각 분석해 주세요.</p>"
        : tile("화면 구성", set.overview) + tile("사용 흐름", set.usability);
  };
  paired.onchange();
}
