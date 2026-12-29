export async function evaluate(page, id) {
  // The guide uses native smooth scrolling on same-page links.
  if (id === "pp-section") {
    await page.waitForFunction(() => {
      const rect = document.getElementById("choosing").getBoundingClientRect();
      return rect.top > -1 && rect.bottom < innerHeight;
    }, null, {timeout:2000}).catch(() => {});
  }
  return page.evaluate(id => {
    const el = s => {
      const node = document.querySelector(s);
      if (!node) throw Error("Missing control " + s);
      return node;
    };
    if (id.startsWith("ffc-")) {
      const open = !el("#palette").hidden && !!el("#palette").getClientRects().length;
      const back = document.activeElement === el("#pal-open");
      if (id === "ffc-focus") return {defect: open || !back,
        evidence: "명령 창 " + (open ? "표시" : "닫힘") + " · 실행 버튼 포커스 " + (back ? "복귀" : "이탈")};
      if (id === "ffc-down") {
        const items = [...document.querySelectorAll("#pal-list .pal-item")];
        if (items.length < 2) throw Error("Missing suggestions");
        const index = items.findIndex(e => e.classList.contains("sel"));
        return {defect: !open || index !== 1, evidence: "명령 창 선택 위치 " + (index+1) + "번째"};
      }
    }
    const open = el("#sidebar").getBoundingClientRect().right > 1;
    if (id === "pp-escape") return {defect: open, evidence: "가이드 목차 " + (open ? "표시" : "숨김")};
    if (id === "pp-section") {
      const top = Math.round(el("#choosing").getBoundingClientRect().top);
      const visible = top >= 0 && top < innerHeight;
      return {defect: open || !visible, evidence: "목차 " + (open ? "표시" : "숨김") +
        " · 차트 선택 절 제목 " + (visible ? "표시" : "미표시")};
    }
    throw Error("Unknown case");
  },id);
}
