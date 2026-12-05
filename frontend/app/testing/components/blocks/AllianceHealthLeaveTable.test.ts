// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";

import LeaveTable from "@components/blocks/AllianceHealthLeaveTable.astro";

async function render(props: Record<string, unknown>) {
  const container = await AstroContainer.create();
  return container.renderToString(LeaveTable, {
    request: new Request("http://localhost:4321/alliance/health/"),
    props: { pilots: [], ...props },
  });
}

test("putting pilots on leave is its own paste-only form", async () => {
  const html = await render({ can_put_on_leave: true });

  const form = html.match(/<form id="alliance-health-bulk-add-leave"[\s\S]*?<\/form>/)?.[0] ?? "";
  expect(form).toContain('value="leave"');
  expect(form).toContain('name="names"');
  expect(form).not.toContain("Select shown");
  expect(html).not.toContain('id="alliance-health-bulk-leave"');
});

test("someone who can't put pilots on leave gets no such form", async () => {
  const html = await render({ can_put_on_leave: false });

  expect(html).not.toContain("alliance-health-bulk-add-leave");
});
