import assert from "node:assert/strict";
import dns from "node:dns/promises";
import http from "node:http";
import net from "node:net";
import { once } from "node:events";
import { test } from "node:test";
import { createGuard, validateTarget } from "../audit/guard.mjs";

async function fixture(t, handler) {
  const server = http.createServer(handler);
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => server.close());
  const port = server.address().port;
  return { server, port, url: "http://127.0.0.1:" + port };
}

async function guardFor(t, url, options) {
  const guard = await createGuard(url, options);
  t.after(() => guard.close());
  return guard;
}

function fetchAt(proxy, url, method = "GET", headers = {}) {
  return new Promise((resolve, reject) => {
    const req = http.request(
      proxy,
      { path: url, agent: false, method, headers },
      (res) => {
        let body = "";
        res.setEncoding("utf8");
        res.on("data", (chunk) => {
          body += chunk;
        });
        res.on("end", () => resolve({ status: res.statusCode, body }));
      },
    );
    req.on("error", reject);
    req.end();
  });
}

async function exchange(t, proxy, raw, until) {
  const socket = net.connect(Number(new URL(proxy).port), "127.0.0.1");
  t.after(() => socket.destroy());
  await once(socket, "connect");
  socket.setEncoding("utf8");
  socket.setTimeout(3000, () =>
    socket.destroy(new Error("local fixture timeout")),
  );
  socket.write(raw);
  let text = "";
  for await (const chunk of socket) {
    text += chunk;
    if (until.test(text)) break;
  }
  return text;
}

test("only public HTTP(S) on standard ports; no private, mapped or numeric aliases", async (t) => {
  t.mock.method(dns, "lookup", () => {
    throw new Error("unexpected name lookup");
  });
  for (const invalid of [
    "file:///tmp",
    "javascript:void(0)",
    "data:text/plain,hello",
    "ftp://localhost",
    "http://example.org:8080",
    "http://user:secret@example.org",
    "http://example.org@127.0.0.1",
    "http://example.org\\@127.0.0.1",
    "http://localhost:3000",
    "http://127.1",
    "http://0x7f000001",
    "http://2130706433",
    "http://169.254.169.254",
    "http://168.63.129.16",
    "http://metadata.google.internal",
    "http://192.168.45.3",
    "http://172.16.0.2",
    "http://10.1.0.1",
    "http://100.64.0.1",
    "http://0.0.0.0",
    "http://224.0.0.1",
    "http://[::1]",
    "http://[fd00::1]",
    "http://[::ffff:127.0.0.1]",
    "http://[64:ff9b::7f00:1]",
    "http://[2002:7f00:1::]",
    "https://localhost.",
    "http://foo.localhost",
    "http://device.home.arpa",
  ])
    await assert.rejects(validateTarget(invalid), /주소/, invalid);
  for (const address of [
    "https://1.1.1.1/",
    "http://[2606:4700:4700::1111]/",
  ]) {
    assert.equal(await validateTarget(address), address);
  }
});

test("loopback needs explicit opt-in, explicit port, canonical host and separate developer server", async () => {
  for (const url of [
    "http://127.0.0.1:5173/",
    "http://localhost:3000/",
    "http://[::1]:8000/",
  ]) {
    assert.equal(await validateTarget(url, { allowLocal: true }), url);
  }
  for (const url of [
    "http://localhost",
    "http://127.1:5173",
    "http://localhost:4699",
    "http://localhost:4806",
    "http://127.0.0.1:4807",
    "http://127.0.0.1:4809",
    "http://127.0.0.1:4811",
    "http://127.0.0.1:4813",
    "http://127.0.0.1:4815",
    "http://127.0.0.1:4817",
    "http://127.0.0.1:4819",
    "http://127.0.0.1:4821",
    "http://localhost:14807",
    "http://[::1]:9222",
    "http://127.0.0.1:9229",
    "http://127.0.0.1:14693",
    "http://0x7f000001:4433",
  ]) {
    await assert.rejects(
      validateTarget(url, {
        allowLocal: true,
        appPort: 14693,
        trackingPort: 14807,
      }),
    );
  }
});

test("DNS rejects mixed answers and pins one validated set through later CONNECTs", async (t) => {
  let reads = 0;
  t.mock.method(dns, "lookup", async (name) => {
    if (name === "mixed.example")
      return [
        { address: "1.1.1.1", family: 4 },
        { address: "::1", family: 6 },
      ];
    assert.equal(name, "audit.example");
    return [{ address: ++reads === 1 ? "1.1.1.1" : "127.0.0.1", family: 4 }];
  });
  await assert.rejects(validateTarget("https://mixed.example/"), /사설망/);
  const guard = await guardFor(t, "https://audit.example/");
  let pinned;
  const create = net.createConnection;
  const endpoint = await fixture(t, (_, res) => res.end("fixture"));
  t.mock.method(net, "createConnection", (options, ...args) => {
    if (options.host !== "audit.example") return create(options, ...args);
    options.lookup(options.host, { all: true }, (_, addresses) => {
      pinned = addresses;
    });
    // No real public connection. The local endpoint stands in for the TLS peer.
    return create(endpoint.port, "127.0.0.1");
  });
  const response = await exchange(
    t,
    guard.proxy,
    "CONNECT audit.example:443 HTTP/1.1\r\nHost: audit.example:443\r\n\r\n",
    /\r\n\r\n/,
  );
  assert.match(response, /^HTTP\/1.1 200 /);
  assert.deepEqual(pinned, [{ address: "1.1.1.1", family: 4 }]);
  assert.equal(reads, 1);
});

test("local HTTP stays on the selected origin, strips proxy credentials, and closes cleanly", async (t) => {
  let hits = 0;
  const endpoint = await fixture(t, (req, res) => {
    hits++;
    res.end(JSON.stringify({ headers: req.headers, path: req.url }));
  });
  const guard = await guardFor(t, endpoint.url, { allowLocal: true });
  const res = await fetchAt(guard.proxy, endpoint.url + "/example?q=1", "GET", {
    host: "not-the-selected-host.invalid",
    authorization: "Basic test",
    "proxy-authorization": "Basic test",
  });
  assert.equal(res.status, 200);
  const details = JSON.parse(res.body);
  assert.equal(details.path, "/example?q=1");
  assert.equal(details.headers.host, new URL(endpoint.url).host);
  assert(
    !details.headers.authorization && !details.headers["proxy-authorization"],
  );
  assert.equal((await fetchAt(guard.proxy, endpoint.url, "POST")).status, 403);
  assert.equal(
    (await fetchAt(guard.proxy, endpoint.url.replace("127.0.0.1", "localhost")))
      .status,
    403,
  );
  const other = await fixture(t, (_, res) => {
    hits++;
    res.end("wrong");
  });
  assert.equal((await fetchAt(guard.proxy, other.url)).status, 403);
  assert.match(
    await exchange(
      t,
      guard.proxy,
      "CONNECT 127.0.0.1:" +
        other.port +
        " HTTP/1.1\r\nHost: localhost\r\n\r\n",
      /\r\n\r\n/,
    ),
    /^HTTP\/1.1 403/,
  );
  guard.blockPort(endpoint.port);
  assert.equal((await fetchAt(guard.proxy, endpoint.url)).status, 403);
  assert.equal(hits, 1);
  await Promise.all([guard.close(), guard.close()]);
});

test("a public start never gains loopback access, even if local inspection is enabled", async (t) => {
  let count = 0;
  const endpoint = await fixture(t, (_, res) => {
    count++;
    res.end();
  });
  const guard = await guardFor(t, "https://1.1.1.1/", { allowLocal: true });
  assert.equal((await fetchAt(guard.proxy, endpoint.url)).status, 403);
  assert.equal(count, 0);
});

test("websocket upgrade observes identical destination restrictions", async (t) => {
  const endpoint = await fixture(t, (_, res) => res.end());
  endpoint.server.on("upgrade", (_, socket) => {
    socket.on("error", () => socket.destroy());
    socket.end(
      "HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n",
    );
  });
  const guard = await guardFor(t, endpoint.url, { allowLocal: true });
  const handshake = (port) =>
    "GET ws://127.0.0.1:" +
    port +
    "/ws HTTP/1.1\r\nHost: localhost\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n";
  assert.match(
    await exchange(t, guard.proxy, handshake(endpoint.port), /\r\n\r\n/),
    /^HTTP\/1.1 101/,
  );
  assert.match(
    await exchange(t, guard.proxy, handshake(4699), /\r\n\r\n/),
    /^HTTP\/1.1 403/,
  );
});

test("obvious secret parameters in the entry URL stay out of persisted results", async () => {
  for (const suffix of [
    "?access_token=test",
    "#id_token=test",
    "#/settings?Api-Key=demo",
    "?ok=1&%70assword=test",
    "?secret=test",
    "?X-Amz-Signature=test",
  ]) {
    await assert.rejects(validateTarget("https://1.1.1.1/" + suffix), /토큰/);
  }
  assert.equal(
    await validateTarget("https://1.1.1.1/?query=test#demo"),
    "https://1.1.1.1/?query=test#demo",
  );
});
