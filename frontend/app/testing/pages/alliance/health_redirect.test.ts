// @vitest-environment node
/**
 * The alliance health page was removed. Old links and bookmarks to
 * /alliance/health/ move permanently to the Manage hub (the Tasks page's
 * Settings tab) instead of a 404.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";

import Health from "../../../src/pages/alliance/health.astro";

test("/alliance/health/ redirects permanently to the Manage hub", async () => {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Health, {
    request: new Request("http://localhost/alliance/health/"),
  });
  expect(response.status).toBe(301);
  expect(response.headers.get("location")).toBe("/tasks/#settings");
});
