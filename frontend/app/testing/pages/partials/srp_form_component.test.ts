// The SRP form partial refuses a program it doesn't know and accepts the
// killmail link the first step accepts (#3450, FLT-20).
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";

import Partial from "../../../src/pages/partials/srp_form_component.astro";
import { srp_frontend_programs } from "@dtypes/layout_components";

const LINK = "https://esi.evetech.net/killmails/126008813/9c92aa157f138da9b5a64abbd8225893f1b8b5f0/";

const render = async (program: string) => {
  const container = await AstroContainer.create();
  const query = new URLSearchParams({ fleet_id: "7", external_killmail_link: LINK, program });
  return container.renderToString(Partial, {
    request: new Request(`http://localhost/partials/srp_form_component/?${query}`),
  });
};

test("an unknown program is refused", async () => {
  const html = await render("made_up_program");
  expect(html).toContain("⚠️");
  expect(html).not.toContain("<form");
});

test("a known program with a trailing-slash killmail link gets the form", async () => {
  const html = await render(srp_frontend_programs[0]);
  expect(html).toContain("<form");
});
