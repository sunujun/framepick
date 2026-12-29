export async function evaluate(page, id) {
  return page.evaluate(id => {
    const box = document.querySelector("#lightbox");
    const image = box?.querySelector("img");
    if (!box || !image) throw Error("Screenshot viewer missing");
    const open = !!box.getClientRects().length && getComputedStyle(box).visibility !== "hidden";
    const active = document.activeElement;
    const screen = image.getAttribute("src");
    const loaded = image.complete && image.naturalWidth > 0;
    if (id === "lumen-wrap") {
      if (!open || !loaded || screen !== "assets/screen3.jpg") throw Error("Photo preview missing");
      const previous = active === box.querySelector("[data-prev]");
      const focus = previous ? "이전 이미지 버튼" : active?.tagName || "없음";
      return { defect: !previous, evidence: "사진 미리보기에서 Tab 이후 포커스 " + focus };
    }
    if (id === "lumen-advance") {
      const video = open && loaded && screen === "assets/screen4.jpg";
      return { defect: !video, evidence: video ? "동영상 재생 화면 이미지 표시" : "동영상 재생 화면 미표시" };
    }
    if (id === "lumen-restore") {
      const back = active === document.querySelector('button.shot[data-src="assets/screen2.jpg"]');
      return { defect: open || !back,
        evidence: "미리보기 " + (open ? "열림" : "닫힘") + " · 설정 화면 썸네일 포커스 " + (back ? "복귀" : "이탈") };
    }
    throw Error("Unknown case");
  },id);
}
