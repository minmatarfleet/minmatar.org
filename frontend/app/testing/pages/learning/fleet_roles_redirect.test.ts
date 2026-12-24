// @vitest-environment node
/**
 * The Fleet Roles pyramid page was removed: the Learning Center's Fleet roles
 * tab lists the guides. Old links and bookmarks move there permanently.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";

import FleetRoles from "../../../src/pages/learning/guides/fleet-roles/index.astro";

test("/learning/guides/fleet-roles/ redirects permanently to the Fleet roles tab", async () => {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(FleetRoles, {
    request: new Request("http://localhost/learning/guides/fleet-roles/"),
  });
  expect(response.status).toBe(301);
  expect(response.headers.get("location")).toBe("/learning/fleet-roles/");
});
