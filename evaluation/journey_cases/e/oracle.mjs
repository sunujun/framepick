export async function evaluate(page, id) {
  if (!["qr-keyboard", "qr-close"].includes(id)) throw Error("알 수 없는 검사");
  const state = await page.evaluate(() => {
    const trigger = document.querySelector("button.about");
    const panel = document.querySelector("#about");
    if (!trigger || !panel) throw Error("정보 창과 여는 버튼을 확인할 수 없음");
    const rect = panel.getBoundingClientRect();
    const css = getComputedStyle(panel);
    return {
      open: rect.width > 0 && rect.height > 0 && css.visibility === "visible" && css.opacity !== "0",
      returned: document.activeElement === trigger
    };
  });
  const text = state.open ? "정보 창이 화면에 남음" : "정보 창이 닫힘";
  if (id === "qr-keyboard") return {defect: state.open, evidence: text};
  return {defect: state.open || !state.returned,
    evidence: text + (state.returned ? " · 여는 버튼에 초점이 돌아옴" : " · 여는 버튼에 초점이 돌아오지 않음")};
}
