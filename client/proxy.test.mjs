import assert from "node:assert/strict";
import { once } from "node:events";
import test from "node:test";
import proxyaddr from "proxy-addr";
import { proxyHops, proxyTrust } from "./proxy.mjs";

test("proxy trust requires an explicit bounded count in Cloud Run", () => {
  assert.equal(proxyHops({}), 0);
  assert.equal(proxyHops({ TRUST_PROXY_HOPS: "2" }), 2);
  assert.throws(() => proxyHops({ K_SERVICE: "website" }));
  for (const value of ["true", "-1", "1.5", "", "100"]) {
    assert.throws(() => proxyHops({ TRUST_PROXY_HOPS: value }));
  }
});

test("Cloudflare and direct ingress both stop at the first untrusted address", () => {
  const trust = proxyTrust({ TRUST_PROXY_HOPS: "1", TRUST_CLOUDFLARE: "1" });
  function resolve(chain) {
    return proxyaddr({ socket: { remoteAddress: "169.254.1.1" }, headers: { "x-forwarded-for": chain } }, trust);
  }
  assert.equal(resolve("9.9.9.9, 8.8.8.8"), "8.8.8.8");
  assert.equal(resolve("9.9.9.9, 8.8.8.8, 173.245.48.10"), "8.8.8.8");
  assert.equal(resolve("9.9.9.9, 2606:4700:4700::1111, 2400:cb00::123"), "2606:4700:4700::1111");
  assert.equal(resolve("9.9.9.9, 2001:4860:4860::8888, 2400:cb00::123"), "2001:4860:4860::8888");
  assert.equal(resolve("9.9.9.9, 173.245.48.10, 8.8.8.8"), "8.8.8.8");
  assert.equal(proxyTrust({ TRUST_PROXY_HOPS: "1" }), 1);
  assert.throws(() => proxyTrust({ TRUST_CLOUDFLARE: "true" }));
});

test("visit proxy strips spoofed metadata, preserves cookies, and limits by trusted client IP", async () => {
  process.env.API_BASE_URL = "http://127.0.0.1:8080";
  process.env.NODE_ENV = "test";
  process.env.TRUST_PROXY_HOPS = "1";
  const { app } = await import("./server.mjs");
  const server = app.listen(0, "127.0.0.1");
  await once(server, "listening");
  const base = `http://127.0.0.1:${server.address().port}`;
  const originalFetch = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, options) => {
    if (new URL(url).origin !== "http://127.0.0.1:8080") {
      return originalFetch(url, options);
    }
    calls.push(options);
    return new Response(null, {
      status: 204,
      headers: [
        ["Set-Cookie", "visitor_id=test; HttpOnly; SameSite=Lax"],
        ["Set-Cookie", "another=value; HttpOnly"],
      ],
    });
  };
  try {
    const body = JSON.stringify({ landing_page: "/articles", utm_source: "linkedin" });
    const response = await fetch(`${base}/api/visit`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Cookie: "visitor_id=existing",
        "X-Forwarded-For": "1.1.1.1, 8.8.8.8",
        "X-Visitor-IP": "9.9.9.9",
        "X-Forwarded-Proto": "https",
      },
      body,
    });
    assert.equal(response.status, 204);
    assert.equal(response.headers.get("Cache-Control"), "no-store");
    assert.equal(response.headers.getSetCookie().length, 2);
    assert.equal(calls[0].headers.get("X-Visitor-IP"), "8.8.8.8");
    assert.equal(calls[0].headers.get("X-Forwarded-For"), null);
    assert.equal(calls[0].headers.get("X-Forwarded-Proto"), null);
    assert.equal(calls[0].headers.get("Cookie"), "visitor_id=existing");
    assert.equal(calls[0].body.toString(), body);

    const oversized = await fetch(`${base}/api/visit`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ landing_page: "x".repeat(9000) }),
    });
    assert.equal(oversized.status, 413);

    for (let index = 0; index < 99; index++) {
      const result = await fetch(`${base}/api/visit`, {
        method: "POST", headers: { "X-Forwarded-For": `1.1.1.${index}, 8.8.8.8` },
      });
      assert.equal(result.status, 204);
    }
    const blocked = await fetch(`${base}/api/visit`, {
      method: "POST", headers: { "X-Forwarded-For": "2.2.2.2, 8.8.8.8" },
    });
    assert.equal(blocked.status, 429);
    const otherVisitor = await fetch(`${base}/api/visit`, {
      method: "POST", headers: { "X-Forwarded-For": "1.1.1.1, 8.8.4.4" },
    });
    assert.equal(otherVisitor.status, 204);
  } finally {
    globalThis.fetch = originalFetch;
    server.closeAllConnections();
    await new Promise((resolve) => server.close(resolve));
  }
});
