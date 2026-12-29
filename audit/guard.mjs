/** Short-lived loopback proxy for a single isolated Chromium run. */
import dns from "node:dns/promises";
import http from "node:http";
import net from "node:net";
import os from "node:os";
import ipaddr from "ipaddr.js";

const LOOPBACK = new Set(["localhost", "127.0.0.1", "[::1]"]);
const INVALID =
  "공개 HTTP(S) 주소 또는 허용한 로컬 개발 주소만 검사할 수 있습니다.";
const PRIVATE = "사설망이나 내부 서비스 주소는 검사할 수 없습니다.";
const GLOBAL_V6 = ipaddr.parseCIDR("2000::/3");

function parseURL(value, websocket = false) {
  if (
    typeof value !== "string" ||
    /[\x00-\x20\x7f\\]/.test(value) ||
    !/^(?:https?|ws):\/\/[^/?#]+/i.test(value) ||
    value.split(/[/?#]/)[2].includes("@")
  )
    throw new Error(INVALID);
  const url = URL.parse(value);
  if (
    !url ||
    url.username ||
    url.password ||
    !(
      ["http:", "https:"].includes(url.protocol) ||
      (websocket && url.protocol === "ws:")
    )
  ) {
    throw new Error(INVALID);
  }
  return url;
}

function isPublic(address, own) {
  if (!net.isIP(address) || address.includes("%")) return false;
  const ip = ipaddr.parse(address);
  // Public unicast only. Reject special-purpose ranges (including mapped
  // IPv4 and v6 transition mechanisms), host interfaces and Azure WireServer.
  return (
    ip.range() === "unicast" &&
    (ip.kind() !== "ipv6" || ip.match(GLOBAL_V6)) &&
    address !== "168.63.129.16" &&
    !own.has(ip.toNormalizedString())
  );
}

async function resolve(host, own) {
  if (net.isIP(host)) {
    if (!isPublic(host, own)) throw new Error(PRIVATE);
    return [{ address: host, family: net.isIP(host) }];
  }
  if (
    !host.includes(".") ||
    /(?:^|\.)(?:localhost|local|internal|home\.arpa|localdomain|onion|intranet)$/.test(
      host,
    )
  ) {
    throw new Error(PRIVATE);
  }
  let timer;
  const deadline = new Promise((_, reject) => {
    timer = setTimeout(
      () => reject(new Error("주소 확인 시간이 초과됐습니다.")),
      6500,
    );
    timer.unref();
  });
  const records = await Promise.race([
    dns.lookup(host, { all: true }),
    deadline,
  ])
    .catch(() => {
      throw new Error("웹사이트의 주소를 확인할 수 없습니다.");
    })
    .finally(() => clearTimeout(timer));
  if (
    !records.length ||
    records.some(({ address }) => !isPublic(address, own))
  ) {
    throw new Error(PRIVATE);
  }
  return records;
}

async function policy(
  value,
  { appPort = 4699, trackingPort = 4807, allowLocal = false, localOnly = false } = {},
) {
  const url = parseURL(value);
  // This entry URL is visible to history and exports. Keep credentials out
  // of it, including OAuth-style fragments and hash-router query strings.
  const secret =
    /^(?:access_token|id_token|refresh_token|token|api_?key|authorization|auth|password|passwd|secret|client_secret|x_amz_signature)$/i;
  const fragment = url.hash.slice(1).replace(/^.*\?/, "");
  for (const params of [url.searchParams, new URLSearchParams(fragment)]) {
    if (
      Array.from(params.keys()).some((key) =>
        secret.test(key.replaceAll("-", "_")),
      )
    )
      throw new Error("비밀번호나 토큰이 없는 공개 주소를 입력하세요.");
  }
  const blocked = new Set([
    4699,
    Number(appPort),
    4806,
    4807,
    4809,
    4811,
    4813,
    4815,
    4817,
    4819,
    4821,
    4823,
    4825,
    4829,
    4831,
    4833,
    4835,
    4837,
    4838,
    4839,
    4840,
    4841,
    4842,
    Number(trackingPort),
    9222,
    9229,
    9230,
    9515,
  ]);
  const local = LOOPBACK.has(url.hostname) && allowLocal === true;
  if (localOnly && (!local || url.protocol !== "http:")) throw new Error(PRIVATE);
  if (local && value.split(/[/?#]/)[2].toLowerCase() !== url.host)
    throw new Error(INVALID);
  const own = new Set(
    Object.values(os.networkInterfaces())
      .flat()
      .filter(Boolean)
      .map(({ address }) =>
        ipaddr.parse(address.split("%")[0]).toNormalizedString(),
      ),
  );
  const pins = new Map();
  async function destination(u) {
    if (localOnly && u.origin !== url.origin) throw new Error(PRIVATE);
    const port = Number(u.port || (u.protocol === "https:" ? 443 : 80));
    const host = u.hostname.replace(/^\[|\]$/g, "").replace(/\.$/, "");
    let addresses;
    if (local && u.host === url.host) {
      if (port < 1024 || blocked.has(port)) throw new Error(PRIVATE);
      const literals = host === "localhost" ? ["127.0.0.1", "::1"] : [host];
      addresses = literals.map((address) => ({
        address,
        family: net.isIP(address),
      }));
    } else {
      if (port !== 80 && port !== 443) throw new Error(INVALID);
      if (!pins.has(host)) {
        if (pins.size >= 512) throw new Error(INVALID);
        pins.set(host, resolve(host, own));
      }
      addresses = await pins.get(host);
    }
    // Node can try different address families, but it cannot resolve the
    // hostname a second time or fall back to any unchecked DNS answers.
    return {
      host,
      port,
      autoSelectFamily: true,
      lookup(_h, opts, done) {
        if (opts.all) done(null, addresses.slice());
        else done(null, addresses[0].address, addresses[0].family);
      },
    };
  }
  await destination(url);
  return {
    url: url.href,
    destination,
    blockPort: (port) => blocked.add(Number(port)),
  };
}

export async function validateTarget(value, options) {
  return (await policy(value, options)).url;
}

const closing = "Connection: close\r\nContent-Length: 0\r\n\r\n";
function reject(socket, status = "403 Forbidden") {
  if (!socket.destroyed) socket.end("HTTP/1.1 " + status + "\r\n" + closing);
}

function headersFor(req, url, upgrade) {
  const headers = { ...req.headers, host: url.host };
  for (const name of [
    "proxy-authorization",
    "proxy-connection",
    "proxy-authenticate",
    "authorization",
    "connection",
    "keep-alive",
    "transfer-encoding",
    "upgrade",
    "content-length",
    "trailer",
    "te",
  ])
    delete headers[name];
  if (upgrade) {
    headers.connection = "Upgrade";
    headers.upgrade = "websocket";
  }
  return headers;
}

export async function createGuard(value, options) {
  const { url, destination, blockPort } = await policy(value, options);
  const server = http.createServer();
  const sockets = new Set();
  let closingPromise;
  let paused = false;
  function pause() {
    paused = true;
    for (const socket of sockets) socket.destroy();
  }
  function resume() {
    paused = false;
  }
  function track(socket) {
    if (paused) return socket.destroy();
    sockets.add(socket);
    socket.once("close", () => sockets.delete(socket));
    socket.on("error", () => socket.destroy());
    socket.setTimeout(45000, () => socket.destroy());
  }
  function pipe(client, remote, clientHead, remoteHead) {
    if (clientHead?.length) remote.write(clientHead);
    if (remoteHead?.length) client.write(remoteHead);
    remote.once("close", () => client.destroy());
    client.once("close", () => remote.destroy());
    client.pipe(remote).pipe(client);
  }
  server.on("connection", track);
  server.on("connect", async (req, client, head) => {
    try {
      if (!/^(?:\[[0-9a-f:]+\]|[a-z0-9._-]+):[0-9]+$/i.test(req.url))
        throw new Error(INVALID);
      const upstream = await destination(parseURL("https://" + req.url));
      if (paused || closingPromise || client.destroyed) return;
      const remote = net.createConnection(upstream);
      track(remote);
      const fail = () => reject(client, "502 Bad Gateway");
      remote.once("error", fail);
      client.once("close", () => remote.destroy());
      remote.once("connect", () => {
        remote.off("error", fail);
        if (client.destroyed) return remote.destroy();
        client.write("HTTP/1.1 200 Connection Established\r\n\r\n");
        pipe(client, remote, head);
      });
    } catch {
      reject(client);
    }
  });

  async function forward(req, res, head) {
    const client = req.socket;
    const upgrade = !res;
    try {
      if (
        !["GET", "HEAD", "OPTIONS"].includes(req.method) ||
        req.headers["transfer-encoding"] ||
        Number(req.headers["content-length"] || 0) !== 0 ||
        (upgrade && req.headers.upgrade?.toLowerCase() !== "websocket")
      )
        throw new Error(INVALID);
      const target = parseURL(req.url, upgrade);
      if (target.protocol === "https:") throw new Error(INVALID); // HTTPS must use CONNECT.
      const pinned = await destination(target);
      if (paused || closingPromise || client.destroyed) return;
      const out = http.request({
        ...pinned,
        method: req.method,
        path: target.pathname + target.search,
        agent: false,
        headers: headersFor(req, target, upgrade),
      });
      out.on("socket", track);
      const fail = () => reject(client, "502 Bad Gateway");
      out.once("error", fail);
      const onClose = () => out.destroy();
      client.once("close", onClose);
      out.once("close", () => client.off("close", onClose));
      out.on("response", (incoming) => {
        if (!res) {
          incoming.destroy();
          return fail();
        }
        incoming.on("error", () => res.destroy());
        res.writeHead(incoming.statusCode, incoming.headers);
        incoming.pipe(res);
      });
      if (upgrade)
        out.once("upgrade", (incoming, remote, buffer) => {
          const lines = ["HTTP/1.1 101 Switching Protocols"];
          for (let i = 0; i < incoming.rawHeaders.length; i += 2) {
            lines.push(
              incoming.rawHeaders[i] + ": " + incoming.rawHeaders[i + 1],
            );
          }
          client.write(lines.join("\r\n") + "\r\n\r\n");
          pipe(client, remote, head, buffer);
        });
      out.end();
    } catch {
      reject(client);
    }
  }
  server.on("request", (req, res) => forward(req, res));
  server.on("upgrade", (req, client, head) => forward(req, null, head));
  await new Promise((done, fail) => {
    server.once("error", fail);
    server.listen(0, "127.0.0.1", () => {
      server.off("error", fail);
      done();
    });
  });
  const port = server.address().port;
  blockPort(port);
  function close() {
    if (!closingPromise) {
      closingPromise = new Promise((done) => server.close(done));
      for (const socket of sockets) socket.destroy();
    }
    return closingPromise;
  }
  return {
    url,
    proxy: "http://127.0.0.1:" + port,
    blockPort,
    close,
    pause,
    resume,
  };
}
