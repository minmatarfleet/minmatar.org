// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const post_alliance_health_status_bulk = vi.fn();
vi.mock("@helpers/api.minmatar.org/alliance_health", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/alliance_health")>()),
  post_alliance_health_status_bulk: (...args: unknown[]) => post_alliance_health_status_bulk(...args),
}));

import BulkStatus from "@/pages/partials/alliance_health_bulk_status_component.astro";
import { bulk_result_mixed } from "../../rust/fixtures/features/corporations-and-tribes";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "ceo" }).encode();
const URL = "http://localhost:4321/partials/alliance_health_bulk_status_component/";

async function post() {
  const body = new FormData();
  body.set("action", "leave");
  body.set("reason", "Gone quiet");
  body.set("names", "Vosk Arran");
  const container = await AstroContainer.create();
  return container.renderToString(BulkStatus, {
    request: new Request(URL, { method: "POST", headers: { cookie: `auth_token=${AUTH_TOKEN}` }, body }),
  });
}

beforeEach(() => {
  post_alliance_health_status_bulk.mockReset();
});

test("queued pilots are shown as queued, with a way to refresh the list", async () => {
  post_alliance_health_status_bulk.mockResolvedValue(bulk_result_mixed);
  const html = await post();

  expect(html).toContain("2 queued");
  expect(html).toContain("Refresh list");
  expect(html).toContain("No Discord linked");
  expect(html).not.toContain("hx-swap-oob");
});

test("a refused request says nothing changed", async () => {
  post_alliance_health_status_bulk.mockImplementation(async () => {
    throw new Error("Say why, for the status history", { cause: 400 });
  });
  const html = await post();

  expect(html).toContain("Nothing changed: Say why, for the status history");
  expect(html).not.toContain("Refresh list");
});

test("a request that fails on the way doesn't claim nothing changed", async () => {
  post_alliance_health_status_bulk.mockImplementation(async () => {
    throw new Error("HTTP error! Status — 504", { cause: 504 });
  });
  const html = await post();

  expect(html).toContain("Some pilots may have changed. Refresh to check.");
  expect(html).not.toContain("Nothing changed");
  expect(html).toContain("Refresh list");
});
