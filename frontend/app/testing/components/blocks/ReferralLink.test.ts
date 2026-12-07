import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import ReferralLink from "@components/blocks/ReferralLink.astro";
import { referral_url } from "@helpers/referral_link";

async function copied_link(link: string) {
  const container = await AstroContainer.create();
  const html = await container.renderToString(ReferralLink, {
    props: { user_id: 3, link },
  });
  return html.match(/<textarea[^>]*>([^<]*)<\/textarea>/)?.[1] ?? "";
}

test("a page with a query keeps it and adds ref with & (#3453)", async () => {
  const link = await copied_link("https://my.minmatar.org/alliance/tribes/?tribe=capitals");

  expect(link).toBe("https://my.minmatar.org/alliance/tribes/?tribe=capitals&amp;ref=3");
  expect(link.split("?")).toHaveLength(2);
});

test("a page without a query gets ?ref", async () => {
  expect(await copied_link("https://my.minmatar.org/fleets/")).toBe("https://my.minmatar.org/fleets/?ref=3");
});

test("referral_url replaces an existing ref and keeps the hash", () => {
  expect(referral_url("/alliance/tribes/?ref=9&tribe=pulse#groups", 3)).toBe("/alliance/tribes/?ref=3&tribe=pulse#groups");
});
