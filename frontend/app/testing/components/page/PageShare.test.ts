// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the pages read auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import * as jose from "jose";
import { describe, expect, test } from "vitest";
import PageTitle from "@components/page/PageTitle.astro";

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 7, username: "pilot", is_superuser: false }).encode()}`;

async function title(path: string, { signed_in = false, locals = {} } = {}) {
  const container = await AstroContainer.create();
  return container.renderToString(PageTitle, {
    slots: { default: "Battle reports" },
    locals,
    request: new Request(`http://localhost${path}`, signed_in ? { headers: { cookie: AUTH } } : {}),
  });
}

describe("the share icon on a page's title", () => {
  test("is on pages people can share, outside the heading's own name", async () => {
    const html = await title("/brs/");
    expect(html).toContain('aria-label="Share this page"');
    expect(html.indexOf("</h1>")).toBeLessThan(html.indexOf("page-share__button"));
  });

  test("is not on pages only you can use", async () => {
    expect(await title("/account/", { signed_in: true })).not.toContain("page-share");
  });

  test("the link carries the pilot's code, and none when signed out", async () => {
    expect(await title("/brs/", { signed_in: true })).toMatch(/searchParams\.set\([^)]*7[^)]*\)/);
    expect(await title("/brs/")).not.toContain("searchParams.set");
  });

  test("a page with two titles shows it on the first", async () => {
    const locals = {};
    expect(await title("/brs/", { locals })).toContain("page-share");
    expect(await title("/brs/", { locals })).not.toContain("page-share");
  });
});
