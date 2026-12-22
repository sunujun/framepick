import lighthouse from "lighthouse";
import desktop from "lighthouse/core/config/desktop-config.js";
import puppeteer from "puppeteer-core";

const tips = {
  "image-alt": [
    "이미지 대체 텍스트 확인",
    "이미지의 목적에 맞게 alt 값을 지정하세요.",
  ],
  "button-name": [
    "버튼 이름 확인",
    "텍스트나 접근성 이름으로 버튼의 목적을 알려 주세요.",
  ],
  "link-name": [
    "링크 이름 확인",
    "링크가 가리키는 내용을 이름만으로 파악할 수 있도록 작성하세요.",
  ],
  label: ["입력 필드 이름 확인", "입력 요소와 해당 라벨을 연결하세요."],
  "color-contrast": [
    "텍스트 대비 확인",
    "실제 배경 위에서 글자색을 확인하고 대비를 조정하세요.",
  ],
  "heading-order": [
    "제목 순서 확인",
    "콘텐츠의 상하 관계에 맞게 제목 단계를 정리하세요.",
  ],
  "document-title": [
    "문서 제목 확인",
    "페이지별로 구분되는 title을 넣어 주세요.",
  ],
  "html-has-lang": [
    "문서 언어 확인",
    "html에 콘텐츠의 기본 언어를 지정하세요.",
  ],
  "meta-description": [
    "검색 설명 확인",
    "페이지의 내용을 요약하는 설명을 작성하세요.",
  ],
  "tap-targets": [
    "터치 영역 비교",
    "모바일에서 인접한 터치 영역이 충분히 떨어져 있는지 확인하세요.",
  ],
  "unused-javascript": [
    "사용되지 않은 자바스크립트",
    "첫 화면에 필요하지 않은 코드의 지연 로드를 검토하세요.",
  ],
  "render-blocking-resources": [
    "첫 화면 렌더링을 막는 리소스",
    "첫 화면에 필요한 CSS와 스크립트를 구분하고 로딩 순서를 점검하세요.",
  ],
  "unsized-images": [
    "이미지 크기 확인",
    "이미지를 불러오기 전에 너비와 높이 또는 종횡비를 지정하세요.",
  ],
};
function clean(s) {
  return String(s || "")
    .replace(/https?:\/\/\S+/g, "")
    .slice(0, 140);
}

export async function measure(
  { url, device, executablePath, args, viewport },
  issues,
) {
  const chrome = await puppeteer.launch({
    executablePath,
    headless: true,
    pipe: true,
    args,
    defaultViewport: viewport,
    timeout: 12000,
  });
  try {
    const page = await chrome.newPage();
    await page.setRequestInterception(true);
    page.on("request", (req) => {
      if (req.isInterceptResolutionHandled()) return;
      const u = URL.parse(req.url());
      const safe =
        ["GET", "HEAD", "OPTIONS"].includes(req.method()) &&
        u &&
        ["https:", "http:", "blob:", "data:", "about:"].includes(u.protocol);
      (safe ? req.continue() : req.abort("blockedbyclient")).catch(() => {});
    });
    const mobile = device === "mobile";
    const opts = {
      logLevel: "error",
      output: "json",
      onlyCategories: ["performance", "accessibility", "seo"],
      formFactor: mobile ? "mobile" : "desktop",
      throttlingMethod: "simulate",
      screenEmulation: {
        mobile,
        width: viewport.width,
        height: viewport.height,
        deviceScaleFactor: 1,
        disabled: false,
      },
      maxWaitForFcp: 11000,
      maxWaitForLoad: 18000,
      networkQuietThresholdMs: 1000,
      cpuQuietThresholdMs: 1000,
      pauseAfterFcpMs: 650,
      pauseAfterLoadMs: 650,
      disableFullPageScreenshot: true,
    };
    const report = await lighthouse(
      url,
      opts,
      mobile ? undefined : desktop,
      page,
    );
    const lhr = report?.lhr;
    if (!lhr || lhr.runtimeError || !lhr.categories) throw Error("incomplete");
    const pct = (id) =>
      Number.isFinite(lhr.categories[id]?.score)
        ? Math.round(lhr.categories[id].score * 100)
        : null;
    const metric = (id, digits = 0) =>
      Number.isFinite(lhr.audits[id]?.numericValue)
        ? Number(lhr.audits[id].numericValue.toFixed(digits))
        : null;
    const failed = [];
    for (const [id, [title, fix]] of Object.entries(tips)) {
      const rec = lhr.audits[id];
      if (!rec || !Number.isFinite(rec.score) || rec.score >= 0.9) continue;
      const items = rec.details?.items || [];
      failed.push(id);
      issues.push({
        source: "Lighthouse",
        level: "warning",
        title,
        detail: clean([id, rec.displayValue].filter(Boolean).join(" · ")),
        fix,
        count: items.length || 1,
        selector: clean(items[0]?.node?.selector),
      });
    }
    const data = {
      performance: pct("performance"),
      accessibility: pct("accessibility"),
      seo: pct("seo"),
      lcp: metric("largest-contentful-paint"),
      fcp: metric("first-contentful-paint"),
      cls: metric("cumulative-layout-shift", 4),
      tbt: metric("total-blocking-time"),
      version: lhr.lighthouseVersion,
      failed,
    };
    if (data.performance === null && data.accessibility === null)
      throw Error("scores missing");
    return data;
  } finally {
    await chrome.close().catch(() => {});
  }
}
