import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { describe, expect, test } from "vitest";
import AllianceMembersTabs from "@components/blocks/AllianceMembersTabs.astro";
import CorporationApplicationItem from "@components/blocks/CorporationApplicationItem.astro";
import CorporationApplyStatus from "@components/blocks/CorporationApplyStatus.astro";
import CorporationItem from "@components/blocks/CorporationItem.astro";
import CorporationMemberItem from "@components/blocks/CorporationMemberItem.astro";
import CorporationsSlider from "@components/blocks/CorporationsSlider.astro";

// Crawl findings for /alliance/corporations/* (#3419).

const render = async (component: any, props: Record<string, unknown>) =>
  (await AstroContainer.create()).renderToString(component, { props });

const corporation = (corporation_id: number, corporation_name: string) => ({
  corporation_id,
  corporation_name,
  alliance_id: 99011978,
  alliance_name: "Minmatar Fleet Alliance",
  corporation_type: "alliance",
  active: true,
  status: "available",
});

describe("alliance member list tabs", () => {
  test("are links with counts, and the current list is marked as the current page", async () => {
    const html = await render(AllianceMembersTabs, {
      active: "unregistered",
      members_count: 1204,
      unregistered_count: 37,
      mains_count: 512,
    });

    expect(html).toContain('aria-label="Member lists"');
    const current = html.match(/<a[^>]*aria-current="page"[^>]*>/g) ?? [];
    expect(current).toHaveLength(1);
    expect(current[0]).toContain('href="/alliance/corporations/members/unregistered/"');
    for (const count of ["1204", "37", "512"]) expect(html).toContain(count);
  });
});

describe("unregistered member rows", () => {
  const unregistered = {
    character_id: 2345,
    character_name: "Kel'dar Atram",
    registered: false,
    exempt: false,
    is_main: true,
  };

  test("don't call an unregistered pilot a main character", async () => {
    const html = await render(CorporationMemberItem, { member: unregistered, corporation_id: 1 });
    expect(html).not.toContain("Main character");
    expect(html).toContain("Unregistered");
  });

  test("drop the Unregistered tag on the list where every row has it", async () => {
    const html = await render(CorporationMemberItem, {
      member: unregistered,
      corporation_id: 1,
      show_unregistered_tag: false,
    });
    expect(html).not.toContain("Unregistered");
  });

  test("still say Main character for a registered main", async () => {
    const html = await render(CorporationMemberItem, {
      member: { ...unregistered, registered: true },
      corporation_id: 1,
    });
    expect(html).toContain("Main character");
  });
});

describe("associate corporation cards", () => {
  const associate = {
    ...corporation(98000001, "Rust Belt Haulers"),
    alliance_id: 99012009,
    alliance_name: "Minmatar Fleet Associates",
    corporation_type: "associate",
    member_count: 42,
  };

  test("show the member count instead of repeating the alliance", async () => {
    const html = await render(CorporationItem, {
      corporation: associate,
      disable_applications: true,
      show_alliance: false,
    });
    expect(html).not.toContain("Minmatar Fleet Associates");
    expect(html).toContain("42 members");
  });

  test("keep the alliance line by default", async () => {
    const html = await render(CorporationItem, { corporation: associate, disable_applications: true });
    expect(html).toContain("Minmatar Fleet Associates");
    expect(html).not.toContain("42 members");
  });
});

describe("corporations carousel", () => {
  const corporations = [
    corporation(98000101, "Rattini Tribe"),
    corporation(98000102, "Soltech Armada"),
    corporation(98000103, "Brand New Corp"),
  ];

  test("lists every slide with its position, and the first is current", async () => {
    const html = await render(CorporationsSlider, { corporations });

    expect(html).toContain('aria-label="Jump to a corporation"');
    // Two corporations with slides, one "newer corporations" slide, and the associates.
    expect(html).toContain("1 of 4");
    for (const label of ["Rattini Tribe", "Soltech Armada", "Newer corporations", "Associates"])
      expect(html).toContain(label);
    expect((html.match(/<button[^>]*aria-pressed="true"/g) ?? []).length).toBe(1);
  });

  test("wraps around, so the previous arrow is there on the first slide", async () => {
    const html = await render(CorporationsSlider, { corporations });
    expect(html).toMatch(/rewind(&#34;|&quot;|")\s*:\s*true/);
    expect(html).toContain('aria-label="Previous slide"');
  });

  test("doesn't reuse the corporations-list id of the grid inside a slide", async () => {
    const html = await render(CorporationsSlider, { corporations });
    expect(html).toContain('id="corporations-slider"');
    expect((html.match(/id="corporations-list"/g) ?? []).length).toBeLessThanOrEqual(1);
  });
});

describe("apply control on a corporation page", () => {
  test("says why the button is disabled for a member, not only in a tooltip", async () => {
    const html = await render(CorporationApplyStatus, {
      corporation: corporation(98000101, "Rattini Tribe"),
      is_user_corporation: true,
    });
    expect(html).toContain("disabled");
    expect(html).toMatch(/<small[^>]*status-text[^>]*>You are member of this corporation<\/small>/);
  });
});

describe("application rows", () => {
  const applied_to = { id: 98726134, name: "Rattini Tribe" };
  const pending = {
    id: 4412,
    applied_corporation: 98726134,
    character_id: 2116401455,
    character_name: "Kel'dar Atram",
    corporation_id: 98685730,
    corporation_name: "Minmatar Fleet Academy",
    status: "pending",
  };
  const unknown = {
    ...pending,
    id: 4414,
    character_id: 0,
    character_name: "Unknown character",
    corporation_id: 0,
    corporation_name: "Unknown corporation",
  };

  test("name an unresolved applicant by the application id, with a View link", async () => {
    const html = await render(CorporationApplicationItem, { application: unknown, corporation: applied_to });
    expect(html).toContain("Application #4414");
    expect(html).not.toContain("Unknown corporation");
    expect(html).toContain('href="/alliance/corporations/application/98726134/4414"');
    expect(html).toMatch(/>\s*Deny\s*</);
  });

  test("show a decided application's outcome and date, and no Deny", async () => {
    const html = await render(CorporationApplicationItem, {
      application: { ...unknown, status: "rejected", updated_at: "2026-10-30T12:00:00Z" },
      corporation: applied_to,
    });
    expect(html).toContain("Rejected");
    expect(html).toContain("Decided Oct 30, 2026");
    expect(html).toContain('href="/alliance/corporations/application/98726134/4414"');
    expect(html).not.toMatch(/>\s*Deny\s*</);
  });

  test("keep View and no outcome on a pending application", async () => {
    const html = await render(CorporationApplicationItem, { application: pending, corporation: applied_to });
    expect(html).toContain('href="/alliance/corporations/application/98726134/4412"');
    expect(html).not.toContain("Decided");
    expect(html).not.toContain("Application #");
  });
});
