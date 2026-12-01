import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import TribeGroupRequirementsEditor from "@components/blocks/TribeGroupRequirementsEditor.astro";
import {
  tribe_group_requirements,
  tribe_group_requirements_last,
} from "../../../rust/fixtures/features/corporations-and-tribes";

const PARTIAL = "/partials/tribe_group_settings_component/?section=requirements&tribe_id=3&group_id=7";

async function render(data: typeof tribe_group_requirements) {
  const container = await AstroContainer.create();
  return container.renderToString(TribeGroupRequirementsEditor, { props: { data, partial_url: PARTIAL } });
}

test("removing a requirement says current members may show as not qualifying", async () => {
  const html = await render(tribe_group_requirements);
  // Requirements are checked live; members are not kept regardless.
  expect(html).toContain('data-confirm-content="Pilots who only meet this option stop qualifying. Current members may show as not qualifying."');
  expect(html).not.toContain("Current members stay");
});

test("removing the last requirement warns that the group opens to every eligible pilot", async () => {
  const html = await render(tribe_group_requirements_last);
  expect(html).toContain('data-confirm-content="This is the last requirement. Without it, any eligible pilot can join."');
});

test("the lead says listed ships feed the capital reports", async () => {
  const html = await render(tribe_group_requirements);
  expect(html).toContain("Listed ships also feed capital reports.");
});
