import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";
import CorporationApplication from "@components/blocks/CorporationApplication.astro";

import CorporationBadge from "@components/blocks/CorporationBadge.astro";
import PilotBadge from "@components/blocks/PilotBadge.astro";
vi.mock("@components/blocks/CorporationBadge.astro");
vi.mock("@components/blocks/PilotBadge.astro");

test("CorporationApplication defaults", async () => {
  vi.mocked(CorporationBadge).mockResolvedValue("CorporationBadge_component");
  vi.mocked(PilotBadge).mockResolvedValue("PilotBadge_component");

  const container = await AstroContainer.create();
  const result = await container.renderToString(CorporationApplication, {
    props: {
      application: {
        id: 12,
        character_id: 9909,
        character_name: "Bob",
        corporation_id: 76,
        corporation_name: "bagok",
        status: "pending",
        alts: [],
        description: "I want to blow up noobs",
      },
      corporation_id: 76,
      corporation_name: "rawr",
    },
  });

  // expect(result).toMatchSnapshot();
});

test("an applicant's description can't run script for the CEO reading it", async () => {
  vi.mocked(CorporationBadge).mockResolvedValue("CorporationBadge_component");
  vi.mocked(PilotBadge).mockResolvedValue("PilotBadge_component");

  const container = await AstroContainer.create();
  const result = await container.renderToString(CorporationApplication, {
    props: {
      application: {
        id: 12,
        character_id: 9909,
        character_name: "Bob",
        corporation_id: 76,
        corporation_name: "bagok",
        status: "pending",
        alts: [],
        description: 'I fly **logi** <img src=x onerror="alert(1)">',
      },
      corporation_id: 76,
      corporation_name: "rawr",
    },
  });

  expect(result).toContain("<strong>logi</strong>");
  expect(result).not.toContain("onerror");
});

test("the activity partial loads below the characters, from ids only", async () => {
  vi.mocked(CorporationBadge).mockResolvedValue("CorporationBadge_component");
  vi.mocked(PilotBadge).mockResolvedValue("PilotBadge_component");

  const container = await AstroContainer.create();
  const result = await container.renderToString(CorporationApplication, {
    props: {
      application: {
        id: 12,
        applied_corporation: 76,
        character_id: 9909,
        character_name: "Bob",
        corporation_id: 1000128,
        corporation_name: "bagok",
        status: "pending",
        alts: [{ character_id: 9910, character_name: "Bob Alt" }],
        description: "I want to blow up noobs",
      },
      corporation_id: 76,
      corporation_name: "rawr",
      show_activity: true,
    },
  });

  // The column shows before the partial loads, and when it is refused or fails.
  expect(result).toContain('id="application-characters"');
  const url = result.match(/hx-get="([^"]*corporation_application_activity_component[^"]*)"/)?.[1] ?? "";
  expect(url).toContain("corporation_id=76");
  expect(url).toContain("application_id=12");
  expect(url).not.toContain("characters");
});

test("applicants (and default callers) see only the character list without the recruiter activity partial", async () => {
  vi.mocked(CorporationBadge).mockResolvedValue("CorporationBadge_component");
  vi.mocked(PilotBadge).mockResolvedValue("PilotBadge_component");

  const container = await AstroContainer.create();
  const result = await container.renderToString(CorporationApplication, {
    props: {
      application: {
        id: 12,
        applied_corporation: 76,
        character_id: 9909,
        character_name: "Bob",
        corporation_id: 1000128,
        corporation_name: "bagok",
        status: "pending",
        alts: [{ character_id: 9910, character_name: "Bob Alt" }],
        description: "I want to blow up noobs",
      },
      corporation_id: 76,
      corporation_name: "rawr",
    },
  });

  expect(result).toContain('id="application-characters"');
  expect(result).not.toContain("corporation_application_activity_component");
  expect(result).not.toContain('id="application-activity-meta"');
  expect(result).not.toContain('id="application-corp-history"');
});
