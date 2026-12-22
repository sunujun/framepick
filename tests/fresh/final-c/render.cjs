const { chromium } = require("playwright");
const path = require("node:path");
const reset = `
*{box-sizing:border-box}body{margin:0;font:16px -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif}
.row,.spread{display:flex;gap:15px;align-items:center}.spread{justify-content:space-between}
button,input{background:none;border:none;color:inherit;padding:0;font:inherit}h1,h2,h3,h4,p{margin:0}small{display:block;font-size:14px}
`;
function wallet(relogin) {
  const item = (label, sub, right) =>
    `<div class="spread line"><div><b>${label}</b>${
      sub ? `<small>${sub}</small>` : ""
    }</div>${
      typeof right === "string"
        ? `<span>${right} &nbsp; ›</span>`
        : `<div class="switch ${right ? "on" : ""}"></div>`
    }</div>`;
  return `<style>body{background:#f1f4f7;color:#18253a}
 header{padding:12px 24px 21px;background:white}
 nav{margin-top:24px;font-size:19px}
 main{margin:25px 17px}
 section{background:white;border-radius:16px;padding:0 18px;margin-bottom:22px}
 h3{margin:0 0 11px 9px;color:#596881;font-size:14px}
 small{margin-top:5px;color:#71809a}
 .line{padding:18px 0}.line+.line{border-top:1px solid #eff1f3}
 .line span{color:#5b6a82}
 .switch{width:44px;background:#c5ced8;border-radius:20px;padding:3px}
 .switch:before{display:block;content:"";border-radius:50%;width:20px;height:20px;background:white}
 .on{background:#306be9}.on:before{margin-left:auto}
 footer{color:#758197;font-size:14px;line-height:1.6;padding:0 9px}
 aside{position:fixed;inset:0;background:#132341a6;display:grid;place-items:center}
 form{width:368px;border-radius:23px;background:white;padding:28px}
 .brand{color:#2060ed;font-size:18px;font-weight:700}
 h2{margin:22px 0 9px}
 label{display:block;margin:24px 0 8px;font-weight:600}
 p{font-size:15px;line-height:1.5;color:#54657e}
 input{width:100%;padding:14px;border:2px solid #306be9;border-radius:11px;font-size:18px}
 button{display:block;background:#2763df;color:white;padding:15px;width:100%;border-radius:12px;margin:24px 0 20px;font-weight:bold}
 </style><header><div class="spread" style="font-size:14px"><b>9:41</b><b>▮▮▮ &nbsp;5G &nbsp; 88%</b></div><nav class="spread"><b style="font-size:26px">‹</b><b>지갑 보안</b><span>⋯</span></nav></header>
 <main>
 <h3>로그인 및 잠금</h3><section>${item(
   "Face ID 사용",
   "얼굴 인식으로 로그인",
   true,
 )}${item("자동 잠금", "앱을 사용하지 않을 때", "3분 후")}${item(
   "비밀번호 변경",
   "",
   "",
 )}</section>
 <h3>거래 보호</h3><section>${item(
   "송금 전 본인 확인",
   "보내기 전에 한 번 더 인증",
   true,
 )}${item("결제 내역 숨기기", "첫 화면에서 결제 금액 숨김", false)}${item(
   "해외 결제 차단",
   "",
   true,
 )}</section>
 <h3>연결된 기기</h3><section>${item("로그인 기기 관리", "", "2대")}</section>
 <footer>보안 규칙은 이 지갑을 이용하는 모든 기기에 적용됩니다. Face ID는 기기마다 따로 등록해 주세요.</footer>
 </main>
 ${
   relogin
     ? `<aside><form><div class="spread"><span class="brand">◈ 하루지갑</span><span>✕</span></div>
 <h2>다시 로그인해 주세요</h2><p>오랫동안 사용하지 않아 로그아웃됐어요.<br>이어서 사용하려면 비밀번호를 입력해 주세요.</p>
 <label>계정 비밀번호</label><input type="password" value="example">
 <button>로그인</button><p style="text-align:center;color:#2763df">비밀번호를 잊으셨나요?</p>
 </form></aside>`
     : ""
 }`;
}
function studio(detail) {
  const wave = (i, big = false) => {
    const w = big ? 880 : 162,
      h = big ? 142 : 44;
    let out = "";
    for (let x = 0; x < w; x += 4) {
      const amp =
        0.08 +
        0.6 * Math.abs(Math.sin(x / 31 + i) * Math.cos(x / 9 + i)) +
        0.2 * Math.cos(x / 12) ** 2 +
        0.07 * Math.sin(31 * x + i);
      const y = Math.max(h * amp, 3);
      out += `<rect x="${x}" y="${
        (h - y) / 2
      }" width="2.2" height="${y}" fill="${
        big && x < w * 0.31
          ? "#ffd183"
          : ["#a3e9d7", "#efa4b0", "#b6aff5", "#99cef9", "#c8e797", "#f1bc8e"][
              i
            ]
      }" rx="1"/>`;
    }
    return `<svg width="${w}" height="${h}">${out}</svg>`;
  };
  const clips = [
    ["Harbor bells", "02:42", "Mar 14"],
    ["Low tide", "07:06", "Mar 14"],
    ["Rocks and wind", "04:30", "Mar 13"],
    ["Boat motor", "01:56", "Mar 13"],
    ["Footsteps on gravel", "00:31", "Mar 11"],
    ["Evening birds", "05:08", "Mar 10"],
  ];
  return `<style>
 body{background:#17191e;color:#f1f3f7}
 .rail{width:215px;background:#101215;position:fixed;inset:0 auto 0 0;padding:26px 16px}
 .brand{font-size:23px;letter-spacing:-.8px;margin:0 8px 43px}
 .rail div{padding:12px;color:#b9bfc9}
 .rail small{color:#828d9e;margin:34px 12px 10px}
 .rail .active{background:#223434;color:#92e1ca;border-radius:8px}
 main{margin-left:215px;padding:0 40px}
 header{height:80px;border-bottom:1px solid #30343b;font-size:15px;color:#b7bbc5}
 button{background:#23272e;padding:11px 17px;border-radius:8px;color:#d5d9df;font-size:15px}
 h1{font-size:33px;font-weight:600;letter-spacing:-1px}
 section{margin:33px 0}
 .table{display:grid;grid-template-columns:56px 1fr 217px 105px 120px 40px;align-items:center;height:77px;border-bottom:1px solid #32363e;color:#b8bfc8}
 .table b{color:white;font-weight:500}
 .play{width:36px;height:36px;border-radius:50%;display:grid;place-items:center;padding:0 0 0 2px;font-size:13px}
 .info{background:#20232a;border:1px solid #30343b;padding:18px;border-radius:13px}
 small{color:#99a3b2}footer{border-top:1px solid #333840;padding-top:20px}
 </style><div class="rail"><h2 class="brand"><span style="color:#92e1ca">◖❚◗</span> Soundbury</h2>
 <div>◷ &nbsp; Recent</div><div>☆ &nbsp; Favorites</div><div>⇩ &nbsp; Downloads</div>
 <small>COLLECTIONS</small><div class="active">◫ &nbsp; Coastal sounds</div><div>◫ &nbsp; Railway</div><div>◫ &nbsp; Voice notes</div></div>
 <main><header class="spread"><div>Field recordings &nbsp; / &nbsp; Coastal sounds${
   detail ? " &nbsp; / &nbsp; Harbor bells" : ""
 }</div><span>Workspace &nbsp; ☰</span></header>
 ${
   detail
     ? `<section class="spread"><div><small style="margin-bottom:10px">Coastal sounds &nbsp; / &nbsp; 1 of 6</small><h1>Harbor bells</h1></div>
 <div class="row"><button>☆ Favorite</button><button>Download WAV</button></div></section>
 <div class="info">${wave(0, true)}
 <div class="spread"><small>00:50 &nbsp; / &nbsp; 02:42</small><div class="row">◀<button class="play" style="background:#b8ecd9;color:#151818">▶</button>▶</div><small>Volume &nbsp; 80%</small></div></div>
 <section><h3>Recording information</h3><div class="spread" style="margin-top:24px">${[
   ["Recorded", "Mar 14, 2026"],
   ["Format", "WAV · Stereo"],
   ["Sample rate", "48 kHz"],
   ["Bit depth", "24 bit"],
   ["File size", "46.7 MB"],
 ]
   .map(
     ([k, v]) => `<div><small style="margin-bottom:8px">${k}</small>${v}</div>`,
   )
   .join("")}</div></section>
 <footer><h3>Field notes</h3><p style="color:#b7bcca;line-height:1.6">Captured from the end of the west pier just before sunset. The regular chime in the foreground comes from a small brass bell on a fishing boat.</p></footer>`
     : `<section class="spread"><div class="row"><h1>Coastal sounds</h1><small>6 recordings</small></div><div class="row"><button>Filter</button><button>Newest first &nbsp; ▾</button></div></section>
 <div class="table" style="height:38px;font-size:14px"><span></span><span>Name</span><span>Waveform</span><span>Duration</span><span>Recorded ↓</span></div>
 ${clips
   .map(
     ([title, duration, date], i) =>
       `<div class="table"><button class="play">▶</button><b>${title}</b>${wave(
         i,
       )}<span>${duration}</span><span>${date}</span><span>•••</span></div>`,
   )
   .join("")}`
 }
 </main>`;
}
(async () => {
  const browser = await chromium.launch();
  try {
    let n = 0;
    for (const [scene, width, height] of [
      [wallet, 414, 860],
      [studio, 1200, 735],
    ]) {
      const page = await browser.newPage({
        viewport: { width, height },
        locale: "ko-KR",
      });
      for (const active of [false, true]) {
        await page.setContent(
          `<!DOCTYPE html><meta charset="utf-8"><style>${reset}</style>${scene(
            active,
          )}`,
        );
        const overflow = await page.evaluate(() => [
          document.documentElement.scrollWidth - innerWidth,
          document.documentElement.scrollHeight - innerHeight,
        ]);
        if (overflow.some((v) => v > 1)) throw Error("Overflow: " + overflow);
        await page.screenshot({
          path: path.join(__dirname, "0" + ++n + ".png"),
        });
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
