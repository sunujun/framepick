import assert from "node:assert/strict";
import { chromium } from "playwright";
import { fieldGroups } from "../audit/field-groups.mjs";

const browser = await chromium.launch();
try {
  for (const width of [390, 1280]) {
    const page = await browser.newPage({ viewport: { width, height: 860 } });
    await page.setContent(`<!doctype html><header><button>Location</button></header>
        <nav><button>Language</button></nav>
        <aside class="facets"><p>Subject</p><p>Duration</p><div hidden>Price</div></aside>
        <section><button aria-haspopup="listbox">Language</button><button>3 Guests</button></section>
        <label id="p">Price</label><input aria-labelledby="p" value="private">
        <input type=password value="private"><button hidden>Colour</button>
        <div id="component"></div>
        <dialog open><button>Date</button></dialog><button style="opacity:0">Level</button>
        <script>document.querySelector('#component').attachShadow({mode:'open'}).innerHTML='<button aria-expanded="false">Category</button>'</script>`);
    const inv = await page.evaluate(fieldGroups);
    const words = new Set(
      inv.items.filter((r) => !r.edge).flatMap((r) => r.tags),
    );
    for (const needed of [1, 3, 4, 5, 6]) assert(words.has(needed));
    assert(!words.has(2) && !words.has(7) && !words.has(8));
    assert(inv.items.some((r) => r.shadow && r.kind === "disclosure"));
    assert(
      !/private|Subject|Language|Price|value|Location/.test(
        JSON.stringify(inv),
      ),
    );
    assert.equal(await page.locator("input").first().inputValue(), "private");
    await page.setContent(
      '<button aria-expanded="true">Price</button><div style="position:fixed;inset:0;background:white"></div>',
    );
    assert.equal((await page.evaluate(fieldGroups)).items.length, 0);
    const pick =
      '<div style="cursor:pointer;width:138px;height:25px" tabindex="0"><span>Option</span><div hidden><input value="private"></div></div>';
    const panel =
      '<section><h2 style="margin:0">Title</h2><div hidden><button>Action</button></div></section>';
    await page.setContent(pick.repeat(3) + panel.repeat(2));
    const extra = await page.evaluate(fieldGroups);
    assert.deepEqual(extra.hints, { focusable: 3, collapsed: 2, pointer: 0 });
    assert(!JSON.stringify(extra).includes("private"));
    const tile = '<div style="height:28px;cursor:pointer">Custom</div>';
    await page.setContent(
      "<div hidden>" +
        "<i></i>".repeat(6600) +
        "</div><aside>" +
        tile.repeat(5) +
        "</aside>",
    );
    const long = await page.evaluate(fieldGroups);
    assert(long.truncated);
    assert.equal(long.hints.pointer, 5);
    assert.equal(long.items.length, 0);
    await page.setContent(
      "<aside>" +
        tile.repeat(5) +
        '</aside><div style="position:fixed;inset:0;background:white"></div>',
    );
    assert.equal((await page.evaluate(fieldGroups)).hints.pointer, 0);
    await page.setContent(
      "<aside>" +
        '<div style="height:30px;cursor:pointer"><input value="stay"></div>'.repeat(
          3,
        ) +
        "</aside>",
    );
    assert.equal((await page.evaluate(fieldGroups)).hints.pointer, 0);

    await page.setContent(`<main>
       <form><input type=radio name=privategroup><input type=radio name=privategroup><input type=radio name=privategroup><input type=checkbox name=privategroup></form>
       <form><input type=radio name=privategroup><input type=radio name=privategroup></form>
       <div role=radiogroup><button role=radio>one</button><button role=radio>two</button></div>
       <input type=radio><input type=radio>
       </main>`);
    const grouped = await page.evaluate(fieldGroups);
    assert(!JSON.stringify(grouped).includes("privategroup"));
    assert.deepEqual(
      grouped.items.filter((t) => t.choiceGroup).map((t) => t.choiceGroup),
      [1, 1, 1, 2, 2, 3, 3],
    );
    await page.close();
    console.log("ok", width);
  }
} finally {
  await browser.close();
}
