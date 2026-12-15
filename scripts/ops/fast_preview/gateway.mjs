// Trusted local adapter. Only Nginx can access this Unix socket.
import { createServer, request } from "node:http";
import { readFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { join } from "node:path";

const [, , root, socket] = process.argv;
const active = join(root, "active");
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
  const headers = { host: req.headers.host, "x-forwarded-proto": "https" };
  for (const name of ["accept", "accept-language", "content-type", "content-length", "origin",
    "user-agent", "x-xsrf-token", "x-oripa-auth-transaction", "x-request-id",
    "x-oripa-client-version", "x-oripa-site-version", "idempotency-key", "x-requested-with", "rsc", "next-url",
    "next-router-state-tree", "next-router-prefetch", "sec-fetch-site", "sec-fetch-mode"]) {
    if (req.headers[name]) headers[name] = req.headers[name];
  }
  if (service === "api") headers.cookie = incoming(req.headers.cookie, realm);
  const backend = request({ socketPath: join(active, service), path: req.url, method: req.method,
    headers, agent: false, timeout: 30000 }, response => {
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

createServer(async (req, res) => {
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
  const api = admin ? /^\/admin\/api\/v2(\/|$)/.test(path) : /^\/api\/v2(\/|$)/.test(path);
  if (!api && /^\/(admin\/api|api|webhooks|agency)(\/|$)/.test(path)) return res.writeHead(404).end();
  if ((api || !["GET", "HEAD"].includes(req.method)) && req.headers["x-oldfast-page"] !== "fast")
    return res.writeHead(409).end();
  upstream(req, res, api ? "api" : admin ? "admin" : "storefront", realm);
}).listen(socket);
