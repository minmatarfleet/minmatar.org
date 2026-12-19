import { afterEach, describe, expect, test, vi } from "vitest";
import { client_ip, forwarded_for } from "@helpers/forwarded_for";

const from = (chain?: string) =>
  forwarded_for(new Request("http://localhost/", { headers: chain ? { "x-forwarded-for": chain } : {} }));

afterEach(() => vi.unstubAllEnvs());

describe("forwarded_for", () => {
  test("passes on the entry the outermost proxy added, not what the visitor sent", () => {
    vi.stubEnv("EDGE_PROXY_HOPS", "1");
    expect(from("198.51.100.1, 203.0.113.9, 10.0.0.2")).toEqual({ "X-Forwarded-For": "203.0.113.9" });
  });

  test("takes the left-most entry when there are fewer than the proxies", () => {
    vi.stubEnv("TRUSTED_PROXY_COUNT", "3");
    expect(from("203.0.113.9")).toEqual({ "X-Forwarded-For": "203.0.113.9" });
  });

  test("sends nothing without a proxy in front", () => {
    expect(from()).toEqual({});
  });
});

describe("client_ip", () => {
  const ip_for = (headers: Record<string, string>) => client_ip(new Request("http://localhost/", { headers }));

  test("is the proxy's hop, not the whole header the visitor can write", () => {
    expect(ip_for({ "x-forwarded-for": "6.6.6.6, 203.0.113.9" })).toBe("203.0.113.9");
  });

  test("falls back to the other headers, then to nothing", () => {
    expect(ip_for({ "cf-connecting-ip": "198.51.100.7" })).toBe("198.51.100.7");
    expect(ip_for({})).toBe("");
  });
});
