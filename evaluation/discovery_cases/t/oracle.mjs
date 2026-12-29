export async function evaluate(page,id) {
  return page.evaluate(id => {
    const launcher = document.getElementById("hamburger-btn");
    const copy = document.getElementById("copy-btn");
    if (!launcher || !copy || copy.disabled) throw Error("Page is not ready");
    const focus = document.activeElement;
    const rect = focus.getBoundingClientRect();
    const visible = focus.contains(document.elementFromPoint(rect.left+rect.width/2, rect.top+rect.height/2));
    const name = focus === launcher ? "메뉴 버튼" : focus === copy ? "복사 버튼" : focus.tagName;
    if (!["hq-order","hq-reverse"].includes(id)) throw Error("Unknown task");
    const expected = id === "hq-order" ? copy : launcher;
    return { defect: focus !== expected || !visible,
      evidence: "포커스 " + name + " · " + (visible ? "화면에 표시됨" : "화면에서 보이지 않음") };
  },id);
}
