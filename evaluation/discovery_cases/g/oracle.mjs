export async function evaluate(page,id) {
  return page.evaluate(id => {
    const visible = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility === "visible";
    if (id === "help-dismiss" || id === "help-back") {
      const help = document.getElementById("homeTranslateModal");
      const opener = document.getElementById("homeTranslateBtn");
      if (!help || !opener) throw Error("Missing dialog or launcher");
      const shown = visible(help);
      const back = document.activeElement === opener;
      return {defect: shown || (id === "help-back" && !back), evidence:
        "번역 안내 창 " + (shown ? "열림" : "닫힘") +
        (id === "help-back" ? " · 열기 버튼 포커스 " + (back ? "복귀" : "이탈") : "")};
    }
    if (id === "nav-escape" || id === "nav-toggle") {
      const menu = document.getElementById("siteNav");
      const opener = document.querySelector(".nav-toggle");
      if (!menu || !opener || !visible(opener)) throw Error("Missing compact navigation");
      const open = visible(menu);
      const expanded = opener.getAttribute("aria-expanded");
      return {defect: open || expanded !== "false",
        evidence: "모바일 메뉴 " + (open ? "표시" : "숨김") + " · aria-expanded=" + expanded};
    }
    throw Error("Unknown outcome");
  },id);
}
