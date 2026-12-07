import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import ButtonTribeMembership from "@components/blocks/ButtonTribeMembership.astro";

async function leave_urls(actions_ui: boolean) {
  const container = await AstroContainer.create();
  const html = await container.renderToString(ButtonTribeMembership, {
    props: {
      target_id: "tribe-group-status",
      title: "Capitals",
      tribe_id: 4,
      group_id: 9,
      membership_id: 21,
      pilots: [],
      membership: { id: 21, status: "active" },
      available_characters: [],
      actions_ui,
    },
  });
  return [...html.matchAll(/hx-delete="([^"]*)"/g)].map((match) => match[1].replaceAll("&amp;", "&").replaceAll("&#38;", "&"));
}

test("Leave group keeps the actions layout and a single ? in its URL (#3453)", async () => {
  const urls = await leave_urls(true);

  expect(urls.length).toBeGreaterThan(0);
  for (const url of urls) {
    expect(url.split("?")).toHaveLength(2);
    const params = new URLSearchParams(url.split("?")[1]);
    expect(params.get("ui")).toBe("actions");
    expect(params.get("tribe_id")).toBe("4");
    expect(params.get("group_id")).toBe("9");
    expect(params.get("membership_id")).toBe("21");
  }
});

test("Leave group without the actions layout sends no ui", async () => {
  const urls = await leave_urls(false);

  expect(urls.length).toBeGreaterThan(0);
  for (const url of urls) {
    expect(url.split("?")).toHaveLength(2);
    expect(new URLSearchParams(url.split("?")[1]).get("ui")).toBeNull();
  }
});
