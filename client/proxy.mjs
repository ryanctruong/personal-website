import { isIP } from "node:net";
import proxyaddr from "proxy-addr";
import cloudflare from "./cloudflare-ips.json" with { type: "json" };

export function proxyHops(env = process.env) {
  const value = env.TRUST_PROXY_HOPS;
  if (value === undefined && env.K_SERVICE) {
    throw new Error("Set TRUST_PROXY_HOPS to the verified ingress proxy count on Cloud Run");
  }
  if (value !== undefined && !/^(0|[1-9][0-9]?)$/.test(value)) {
    throw new Error("TRUST_PROXY_HOPS must be an integer from 0 to 99");
  }
  return Number(value ?? 0);
}

export function proxyTrust(env = process.env) {
  const hops = proxyHops(env);
  if (env.TRUST_CLOUDFLARE !== undefined && !["0", "1"].includes(env.TRUST_CLOUDFLARE)) {
    throw new Error("TRUST_CLOUDFLARE must be 0 or 1");
  }
  if (env.TRUST_CLOUDFLARE !== "1") return hops;
  const isCloudflare = proxyaddr.compile(cloudflare.ranges);
  return (address, index) => index < hops || (index === hops && isCloudflare(address));
}

export function visitorIp(request) {
  const ip = request.ip;
  return isIP(ip ?? "") ? ip : undefined;
}
