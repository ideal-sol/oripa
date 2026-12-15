// Trusted local adapter. Only Nginx can access this Unix socket.
import { Agent, createServer, request } from "node:http";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { join } from "node:path";

const [, , root, socket] = process.argv;
const active = join(root, "active");
// HTTP/2 bursts can exceed the Unix relay listen backlog. Queue reads per
// socket path, never pool connections across revisions or retry mutations.
const reads = new Agent({ keepAlive: false, maxSockets: 3 });
const hosts = new Map([
  ["test.luxe-pack.biz", "user"],
  ["admin-test.luxe-pack.biz", "admin"],
]);

// Capture the mode in the document, not a cookie shared by old and new tabs.
const bootstrap = String.raw`<script>
(() => {
  const original = window.fetch;
  window.fetch = function (url, options) {
    const req = new Request(url, options);
    if (new URL(req.url).origin === location.origin) req.headers.set("X-Oldfast-Page", "fast");
    return original.call(window, req);
  };
  const open = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (...args) {
    open.apply(this, args);
    if (new URL(args[1], location.href).origin === location.origin)
      this.setRequestHeader("X-Oldfast-Page", "fast");
  };
  const cookies = Object.getOwnPropertyDescriptor(Document.prototype, "cookie");
  Object.defineProperty(document, "cookie", {
    get() {
      return cookies.get.call(document).split("; ").filter(s => s.startsWith("__Host-oldfast_"))
        .map(s => s.replace("__Host-oldfast_", "__Host-oripa_")).join("; ");
    },
    set(value) { cookies.set.call(document, value.replace(/^__Host-oripa_/, "__Host-oldfast_")); }
  });
  addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
})();
</script>`;

function names(realm) {
  const allowed = [realm + "_session", realm + "_xsrf"];
  if (realm === "admin") allowed.push("admin_auth_transaction");
  return allowed;
}

function incoming(raw, realm) {
  const allowed = names(realm).map(name => "__Host-oldfast_" + name);
  return (raw ?? "").split(/;\s*/).filter(pair => allowed.includes(pair.split("=")[0]))
    .map(pair => pair.replace("__Host-oldfast_", "__Host-oripa_")).join("; ");
}

function outgoing(lines, realm) {
  const allowed = names(realm).map(name => "__Host-oripa_" + name);
  return lines.filter(line => allowed.includes(line.split("=")[0]) && !/;\s*domain=/i.test(line))
    .map(line => line.replace("__Host-oripa_", "__Host-oldfast_"));
}

function upstream(req, res, service, realm) {
  const headers = { host: req.headers.host, "x-forwarded-proto": "https", connection: "close" };
  for (const name of ["accept", "accept-language", "content-type", "content-length", "origin",
    "user-agent", "x-xsrf-token", "x-oripa-auth-transaction", "x-request-id",
    "x-oripa-client-version", "x-oripa-site-version", "idempotency-key", "x-requested-with", "rsc", "next-url",
    "next-router-state-tree", "next-router-prefetch", "sec-fetch-site", "sec-fetch-mode"]) {
    if (req.headers[name]) headers[name] = req.headers[name];
  }
  if (service === "api") headers.cookie = incoming(req.headers.cookie, realm);
  // The dev overlay font also uses Next's loopback origin check.
  if (service !== "api" && req.method === "GET" && req.url === "/__nextjs_font/geist-latin.woff2"
      && headers.origin === "https://" + headers.host) headers.origin = "http://127.0.0.1:8000";
  const backend = request({ socketPath: join(active, service), path: req.url, method: req.method,
    headers, agent: ["GET", "HEAD"].includes(req.method) ? reads : false, timeout: 30000 }, response => {
    const type = response.headers["content-type"] ?? "";
    const html = service !== "api" && /^text\/html\b/i.test(type);
    const cookies = service === "api" ? outgoing(response.headers["set-cookie"] ?? [], realm) : [];
    if (html) {
      for (const name of names(realm)) {
        cookies.push("__Host-oripa_" + name + "=; Secure; Path=/; Max-Age=0; SameSite=Strict");
      }
    }
    if (cookies.length) res.setHeader("Set-Cookie", cookies);
    for (const name of ["content-type", "content-language", "vary", "retry-after", "x-oripa-api-version",
      "x-request-id", "idempotency-replayed", "content-disposition"]) {
      if (response.headers[name]) res.setHeader(name, response.headers[name]);
    }
    const location = response.headers.location;
    if (location && /^\/(?![\/\\])/.test(location)) res.setHeader("Location", location);
    res.statusCode = response.statusCode;
    response.on("error", () => res.destroy());
    if (!html) return response.pipe(res);
    // Inject before any client script without invalidating a split UTF-8 character.
    let prefix = Buffer.alloc(0);
    let injected = false;
    response.on("data", chunk => {
      if (injected) return res.write(chunk);
      prefix = Buffer.concat([prefix, chunk]);
      const index = prefix.indexOf("<head>");
      if (index < 0 && prefix.length < 65536) return;
      if (index < 0) return res.destroy();
      res.write(prefix.subarray(0, index + 6));
      res.write(bootstrap);
      res.write(prefix.subarray(index + 6));
      injected = true;
    });
    response.on("end", () => injected ? res.end() : res.writeHead(502).end());
  });
  backend.on("timeout", () => backend.destroy());
  backend.on("error", () => res.headersSent ? res.destroy() : res.writeHead(502).end());
  req.pipe(backend);
}

// Use the existing fenced OLD public reader. No storage keys, mounts, caller
// headers, query strings, redirects or response cookies cross this boundary.
const reader = process.argv[4] ?? "/run/nginx/oldtest-private/api.sock";
const uuid = "[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}";
const contentImage = new RegExp("^/api/v2/content/assets/" + uuid + "$");
const catalogImage = new RegExp("^/api/v2/catalog/presentation-assets/" + uuid + "/content$");

function image(req, res, socketPath, fallback) {
  const backend = request({
    socketPath, path: req.url, method: req.method, agent: reads, timeout: 30000,
    headers: { host: "test.luxe-pack.biz", "x-forwarded-proto": "https", connection: "close" },
  }, response => {
    const type = response.headers["content-type"] ?? "";
    if (response.statusCode === 404 && fallback) {
      response.resume();
      return image(req, res, fallback);
    }
    if (response.statusCode !== 200 || !/^image\/(jpeg|png|webp|gif|avif)$/i.test(type)) {
      response.resume();
      return res.writeHead(response.statusCode >= 500 ? 502 : 404).end();
    }
    res.writeHead(200, { "Content-Type": type, "X-Content-Type-Options": "nosniff" });
    response.on("error", () => res.destroy());
    response.pipe(res);
  });
  backend.on("timeout", () => backend.destroy());
  backend.on("error", () => res.headersSent ? res.destroy() : res.writeHead(502).end());
  res.once("close", () => backend.destroy());
  backend.end();
}

const gateway = createServer(async (req, res) => {
  const realm = hosts.get(req.headers.host);
  if (!realm || !existsSync(join(root, "fast.enabled"))) return res.writeHead(409).end();
  const path = req.url.split("?")[0];
  if (!/^\/(?!\/)/.test(path) || /\\|%2f|%5c|%2e|\.\./i.test(path)) return res.writeHead(400).end();
  if (path === "/_oldfast/revision") {
    try {
      const body = await readFile(join(active, "revision.json"));
      res.writeHead(200, { "content-type": "application/json" }).end(body);
    } catch { res.writeHead(503).end(); }
    return;
  }
  const admin = realm === "admin";
  if (!admin && ["GET", "HEAD"].includes(req.method)) {
    // Prefer local uploads on the content route. The catalog reader checks
    // publication references and the stored checksum before serving bytes.
    if (contentImage.test(req.url)) return image(req, res, join(active, "api"), reader);
    if (catalogImage.test(req.url)) return image(req, res, reader);
  }
  const api = admin ? /^\/admin\/api\/v2(\/|$)/.test(path) : /^\/api\/v2(\/|$)/.test(path);
  if (!api && /^\/(admin\/api|api|webhooks|agency)(\/|$)/.test(path)) return res.writeHead(404).end();
  if ((api || !["GET", "HEAD"].includes(req.method)) && req.headers["x-oldfast-page"] !== "fast")
    return res.writeHead(409).end();
  upstream(req, res, api ? "api" : admin ? "admin" : "storefront", realm);
});

gateway.on("upgrade", async (req, client, head) => {
  client.on("error", () => client.destroy());
  const deny = () => client.end("HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n");
  const { host, origin, upgrade } = req.headers;
  const key = req.headers["sec-websocket-key"];
  if (!hosts.has(host) || origin !== "https://" + host || req.method !== "GET"
      || !/^\/_next\/hmr(?:\?id=[A-Za-z0-9_-]{1,64})?$/.test(req.url)
      || upgrade?.toLowerCase() !== "websocket" || req.headers["sec-websocket-version"] !== "13"
      || !/^[A-Za-z0-9+/]{22}==$/.test(key) || !existsSync(join(root, "fast.enabled"))) return deny();
  const service = hosts.get(host) === "admin" ? "admin" : "storefront";
  const generation = async () => {
    const revision = JSON.parse(await readFile(join(active, "revision.json")));
    return revision[service]?.mode === "dev" ? revision[service].id : null;
  };
  const id = await generation().catch(() => null);
  if (!/^[a-f0-9]{20}$/.test(id)) return deny();
  // Only after checking the browser's exact HTTPS origin, start a separate
  // loopback-origin handshake to this generation's isolated Next server.
  const backend = request({
    socketPath: join(root, id, "http"), path: req.url, agent: false, timeout: 10000,
    headers: { Host: "127.0.0.1:8000", Origin: "http://127.0.0.1:8000",
      Connection: "Upgrade", Upgrade: "websocket",
      "Sec-WebSocket-Key": key, "Sec-WebSocket-Version": "13" },
  });
  client.once("close", () => backend.destroy());
  backend.on("timeout", () => backend.destroy());
  backend.on("error", deny);
  backend.on("response", response => { response.resume(); deny(); });
  backend.on("upgrade", (response, peer, initial) => {
    const accept = createHash("sha1").update(key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest("base64");
    if (response.statusCode !== 101 || response.headers["sec-websocket-accept"] !== accept
        || client.destroyed || !existsSync(join(root, "fast.enabled"))) {
      peer.destroy();
      return deny();
    }
    peer.setTimeout(0);
    client.write("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
      + "Sec-WebSocket-Accept: " + accept + "\r\n\r\n");
    const monitor = setInterval(async () => {
      if (!existsSync(join(root, "fast.enabled")) || await generation().catch(() => null) !== id) peer.destroy();
    }, 2000);
    peer.on("error", () => peer.destroy());
    peer.on("close", () => { clearInterval(monitor); client.destroy(); });
    client.on("close", () => peer.destroy());
    if (initial.length) client.write(initial);
    if (head.length) peer.write(head);
    peer.pipe(client).pipe(peer);
  });
  backend.end();
});
gateway.listen(socket);
