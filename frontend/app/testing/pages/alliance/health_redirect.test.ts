// @vitest-environment node
/**
 * The alliance health page was removed. Old links and bookmarks to
 * /alliance/health/ lead to Admin instead of a 404.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";

import Health from "../../../src/pages/alliance/health.astro";

test("/alliance/health/ redirects to Admin", async () => {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Health, {
    request: new Request("http://localhost/alliance/health/"),
  });
  expect(response.status).toBe(302);
  expect(response.headers.get("location")).toBe("/admin/");
});
