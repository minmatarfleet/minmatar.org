// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";

import type { PostTag } from "@dtypes/api.minmatar.org";
import {
  CONTENT_HUB_LINK_TABS,
  CONTENT_HUB_TAG_TABS,
  PROPAGANDA_META,
  content_hub_meta,
  resolve_content_hub_route,
} from "@helpers/content_hub";

const TAGS: PostTag[] = [
  { tag_id: 1, tag: "Propaganda" },
  { tag_id: 2, tag: "Metropolis" },
  { tag_id: 3, tag: "Frontlines" },
  { tag_id: 4, tag: "Dispatches" },
];

vi.mock("@helpers/api.minmatar.org/posts", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/posts")>()),
  get_posts_tags: async () => TAGS,
}));
vi.mock("@helpers/fetching/posts", async (original) => ({
  ...(await original<typeof import("@helpers/fetching/posts")>()),
  fetch_posts_by_tags: async () => [],
}));
vi.mock("@helpers/thinkspeak", () => ({ can_manage_content: async () => false }));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({}),
}));

import ContentSections from "@/pages/partials/content_sections_component2.astro";

async function render(tag: string) {
  const container = await AstroContainer.create();
  return container.renderToResponse(ContentSections, {
    request: new Request(`http://localhost:4321/partials/content_sections_component2/?state=published&tag=${tag}`),
    params: { tag },
  });
}

test("a tab that is not a post tag redirects to its page instead of the first tag's feed", () => {
  for (const tab of CONTENT_HUB_LINK_TABS) {
    expect(resolve_content_hub_route(tab.slug, TAGS)).toEqual({ kind: "redirect", path: tab.path });
  }
  expect(resolve_content_hub_route("Campaigns", TAGS)).toEqual({ kind: "redirect", path: "/campaigns/" });
});

test("an unknown tag is not found rather than falling back to the first tag", () => {
  expect(resolve_content_hub_route("Nonsense", TAGS)).toEqual({ kind: "not_found" });
  expect(resolve_content_hub_route(undefined, TAGS)).toEqual({ kind: "not_found" });
});

test("a real tag resolves to itself", () => {
  expect(resolve_content_hub_route("Frontlines", TAGS)).toEqual({ kind: "tag", tag: TAGS[2] });
});

test("each tag shows its own title and description", () => {
  expect(content_hub_meta("Metropolis")).toMatchObject({ title: "Metropolis Daily News", description_key: "metropolis_description" });
  expect(content_hub_meta("Frontlines")).toMatchObject({ title: "Frontlines", description_key: "frontlines_description" });
  expect(content_hub_meta("Propaganda")).toMatchObject({ title: "Propaganda Poster", description_key: "odd_bunch_description" });
  expect(content_hub_meta("Dispatches")).toMatchObject({ title: "Dispatches", description_key: "dispatches_description" });
  expect(content_hub_meta("Waifu Wars")).toMatchObject({ title: "The Waifu Wars", description_key: "waifus_description" });
});

test("every tab tag has meta, and a tag without meta still gets a title", () => {
  for (const tab of CONTENT_HUB_TAG_TABS) expect(PROPAGANDA_META[tab.tag]).toBeDefined();
  expect(content_hub_meta("Brand New")).toEqual({ title: "Brand New", description_key: "", hash: "Brand_New" });
});

test("the hub serves a tag with its own description, 404s an unknown one and redirects Campaigns", async () => {
  const frontlines = await render("Frontlines");
  expect(frontlines.status).toBe(200);
  const html = await frontlines.text();
  expect(html).toContain("The Minmatar Feet Alliance wartime bulletin.");
  expect(html).not.toContain("Unbiased news from the Minmatar Republic");

  expect((await render("Nonsense")).status).toBe(404);
  const campaigns = await render("Campaigns");
  expect(campaigns.status).toBe(301);
  expect(campaigns.headers.get("location")).toMatch(/\/campaigns\/$/);
});
