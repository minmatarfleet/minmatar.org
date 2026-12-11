import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";
import CorporationApplicationItem from "@components/blocks/CorporationApplicationItem.astro";

test("CorporationApplicationItem defaults", async () => {
  const container = await AstroContainer.create();
  const result = await container.renderToString(CorporationApplicationItem, {
    props: {
      application: {
        character_id: 9909,
        character_name: "Bob",
        corporation_id: 76,
        corporation_name: "bagok",
        status: "pending",
      },
      corporation: {
        id: 76,
      },
    },
  });

  // expect(result).toMatchSnapshot();
});

test("Deny opens the destructive confirmation naming the applicant (#3226)", async () => {
  const container = await AstroContainer.create();
  const result = await container.renderToString(CorporationApplicationItem, {
    props: {
      application: {
        id: 12,
        character_id: 0,
        character_name: "Bob",
        corporation_id: 76,
        corporation_name: "bagok",
        status: "pending",
      },
      corporation: { id: 76, name: "bagok" },
    },
  });

  const html = result.replaceAll("&quot;", '"').replaceAll("&#34;", '"');
  expect(html).toContain("show_destructive_confirm({");
  expect(html).toContain('target: "Bob"');
  expect(html).not.toContain("danger: true");
});
