// @vitest-environment node
/**
 * The old /intel/structures pages only ever showed hard-coded sample data.
 * Universe > Structures does that job now, so old links and bookmarks move
 * there permanently instead of showing sample data or a 404.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { describe, expect, test } from "vitest";

import StructureList from "../../../src/pages/intel/structures.astro";
import StructurePage from "../../../src/pages/intel/structures/[id].astro";

describe("old intel structure pages", () => {
  test("/intel/structures/ redirects permanently to the Universe structures tab", async () => {
    const container = await AstroContainer.create();
    const response = await container.renderToResponse(StructureList, {
      request: new Request("http://localhost/intel/structures/"),
    });
    expect(response.status).toBe(301);
    expect(response.headers.get("location")).toBe("/universe/#structures");
  });

  test("/intel/structures/<id>/ redirects permanently to the Universe structures tab", async () => {
    const container = await AstroContainer.create();
    const response = await container.renderToResponse(StructurePage, {
      request: new Request("http://localhost/intel/structures/y9_mdg_blaster/"),
      params: { id: "y9_mdg_blaster" },
    });
    expect(response.status).toBe(301);
    expect(response.headers.get("location")).toBe("/universe/#structures");
  });
});
