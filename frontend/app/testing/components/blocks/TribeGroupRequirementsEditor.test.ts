import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import TribeGroupRequirementsEditor from "@components/blocks/TribeGroupRequirementsEditor.astro";
import {
  tribe_group_requirements,
  tribe_group_requirements_inactive_staging,
  tribe_group_requirements_last,
} from "../../../rust/fixtures/features/corporations-and-tribes";

const PARTIAL = "/partials/tribe_group_settings_component/?section=requirements&tribe_id=3&group_id=7";

async function render(data: typeof tribe_group_requirements, editing: unknown = null) {
  const container = await AstroContainer.create();
  return container.renderToString(TribeGroupRequirementsEditor, { props: { data, partial_url: PARTIAL, editing } });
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

test("an inactive staging is named, ticked and removable on the ship that has it only", async () => {
  const html = await render(tribe_group_requirements_inactive_staging, {
    id: 11,
    draft: {
      skills: [],
      ships: [
        { type_id: 19722, location_ids: [1022167642188, 1022734985679] },
        { type_id: 73790, location_ids: [] },
      ],
    },
    names: { 19722: "Naglfar", 73790: "Naglfar Fleet Issue" },
  });
  const inactive = [...html.matchAll(/<input[^>]*value="1022734985679"[^>]*>/g)].map((m) => m[0]);
  expect(inactive).toHaveLength(1);
  expect(inactive[0]).toContain('name="ship_loc_0"');
  expect(inactive[0]).toMatch(/checked/);
  expect(html).toContain("Old Hek - Staging (no longer a staging)");
});

test("the list names an inactive staging and has one Requirements title", async () => {
  const html = await render(tribe_group_requirements_inactive_staging);
  expect(html).toContain("Old Hek - Staging");
  expect(html).not.toMatch(/: [^<]*1022734985679/);
  expect(html.match(/>Requirements</g) ?? []).toHaveLength(1);
});

test("the skill and ship pickers say what they search (TRB-17)", async () => {
  const html = await render(tribe_group_requirements, {
    id: 11,
    draft: { skills: [{ type_id: 3348, level: 4 }], ships: [{ type_id: 19722, location_ids: [] }] },
    names: { 3348: "Leadership", 19722: "Naglfar" },
  });
  expect(html).toContain('placeholder="Skill name"');
  expect(html).toContain('placeholder="Ship name"');
  expect(html).not.toContain("Ship, module or item name");
});
