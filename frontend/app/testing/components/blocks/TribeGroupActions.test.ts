import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import type { TribeGroup, TribeMembership } from "@dtypes/api.minmatar.org";
import TribeGroupActions from "@components/blocks/TribeGroupActions.astro";

const group = { id: 9, tribe_id: 4, name: "Capitals", can_apply: true, can_manage: false } as TribeGroup;

async function render(status: string | null, overrides: Record<string, unknown> = {}) {
  const container = await AstroContainer.create();
  return container.renderToString(TribeGroupActions, {
    props: {
      group,
      tribe_id: 4,
      group_id: 9,
      is_auth: true,
      is_leader: false,
      user_characters: [],
      available_characters: [],
      membership_by_group: new Map([[9, status ? ({ id: 21, status } as TribeMembership) : null]]),
      ...overrides,
    },
  });
}

test("A pending application shows Application pending next to the actions (TRB-2)", async () => {
  const html = await render("pending");
  expect(html).toContain("Application pending");
});

test("An active membership shows no pending tag", async () => {
  const html = await render("active");
  expect(html).not.toContain("Application pending");
});

test("Withdraw keeps the actions layout and a single ? in its URL (TRB-1)", async () => {
  const html = await render("pending");
  const urls = [...html.matchAll(/hx-delete="([^"]*)"/g)].map((match) => match[1].replaceAll("&amp;", "&").replaceAll("&#38;", "&"));

  expect(urls).toHaveLength(1);
  expect(urls[0].split("?")).toHaveLength(2);
  const params = new URLSearchParams(urls[0].split("?")[1]);
  expect(params.get("ui")).toBe("actions");
  expect(params.get("tribe_id")).toBe("4");
  expect(params.get("group_id")).toBe("9");
  expect(params.get("membership_id")).toBe("21");
});

test("A logged-out pilot gets Sign in to apply as the primary", async () => {
  const html = await render(null, { is_auth: false });
  expect(html).toContain("Sign in to apply");
  expect(html).not.toContain("hx-delete");
});

test("A chief sees no membership action on their own group", async () => {
  const html = await render(null, { is_leader: true });
  expect(html).not.toContain("tribe-group-actions");
});

test("A trial pilot sees why they can't apply instead of the Apply button", async () => {
  const html = await render(null, {
    group: { ...group, require_off_trial: true } as TribeGroup,
    user_on_trial: true,
  });
  expect(html).toContain("tribe-group-actions__blocked");
});

test("A pending application offers Withdraw behind a confirm", async () => {
  const html = await render("pending");
  expect(html).toContain("Withdraw");
  expect(html.match(/hx-delete=/g)).toHaveLength(1);
});
