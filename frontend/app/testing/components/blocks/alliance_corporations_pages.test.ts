import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { afterAll, beforeAll, describe, expect, test, vi } from "vitest";
import CorporationApplicationItem from "@components/blocks/CorporationApplicationItem.astro";
import CorporationFacts from "@components/blocks/CorporationFacts.astro";
import CorporationItem from "@components/blocks/CorporationItem.astro";
import CorporationAboutIntro from "@components/blocks/CorporationAboutIntro.astro";
import CorporationLogoRow from "@components/blocks/CorporationLogoRow.astro";
import CorporationMemberItem from "@components/blocks/CorporationMemberItem.astro";
import CorporationsSlider from "@components/blocks/CorporationsSlider.astro";
import { corporation_logo_items } from "@helpers/corporations/showcase";
import { alliance_members_tabs } from "@helpers/page_tabs";

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date("2026-12-28T12:00:00Z")); });
afterAll(() => { vi.useRealTimers(); });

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
  const tabs = (unregistered: number) =>
    alliance_members_tabs((key) => key, (path) => path, { members: 1204, unregistered, mains: 512 });

  test("each list has its own address and count", () => {
    expect(tabs(37).map(({ href, meta }) => [href, meta])).toEqual([
      ["/alliance/corporations/members/", "1204"],
      ["/alliance/corporations/members/unregistered/", "37"],
      ["/alliance/corporations/members/mains/", "512"],
    ]);
  });

  test("unregistered pilots stand out only when there are some", () => {
    expect(tabs(37)[1].flag).toBe("attention");
    expect(tabs(0)[1].flag).toBeUndefined();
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

describe("a corporation that isn't taking applications", () => {
  const closed = { ...corporation(98000004, "Belt to Asteroid"), active: false };

  test("says so on its card, with nothing to press", async () => {
    const html = await render(CorporationItem, { corporation: { ...closed, status: "available" } });
    expect(html).toContain("Not taking applications");
    expect(html).not.toContain("director access");
  });

  test("still shows its own pilots as joined", async () => {
    const html = await render(CorporationItem, {
      corporation: { ...closed, status: "available" },
      is_user_corporation: true,
    });
    expect(html).toContain("Joined");
    expect(html).not.toContain("Not taking applications");
  });

  test("says so at the top of its page, only while closed", async () => {
    const page = { ...closed, type: "alliance", alliance_name: "Minmatar Fleet Alliance" };
    expect(await render(CorporationFacts, { corporation: page })).toContain("Not taking applications");
    expect(await render(CorporationFacts, { corporation: { ...page, active: true } })).not.toContain("Not taking applications");
  });
});

describe("corporations carousel", () => {
  const corporations = [
    corporation(98000101, "Rattini Tribe"),
    corporation(98000102, "Soltech Armada"),
    corporation(98000103, "Brand New Corp"),
  ];

  test("gives every corporation its own logo and slide, and the first is current", async () => {
    const html = await render(CorporationsSlider, { corporations });

    expect(html).toContain('aria-label="Jump to a corporation"');
    // Three corporations and the associates, each a slide and a logo.
    expect(html.match(/<div class="swiper-slide"/g)).toHaveLength(4);
    const logos: string[] = html.match(/<button[^>]*aria-pressed="(true|false)"[^>]*>/g) ?? [];
    expect(logos).toHaveLength(4);
    expect(logos.filter((logo) => logo.includes('aria-pressed="true"'))).toHaveLength(1);
    expect(logos.find((logo) => logo.includes('aria-pressed="true"'))).toContain('x-on:click="go(0)"');
    expect(html).not.toContain("1 of 4");
  });

  test("draws silhouettes for a corporation without art, with a link to its page", async () => {
    const html = await render(CorporationsSlider, { corporations });
    const slide = html.slice(html.indexOf('data-hash="Brand_New_Corp"'), html.indexOf('data-hash="Minmatar_Fleet_Associates"'));
    expect(slide).toContain("/images/corporations/fleet/ceos.png");
    expect(slide).toContain('href="/alliance/corporations/brand-new-corp/?browse=corporations"');
  });

  test("draws Redux. with its own art, and its headline as safe markdown", async () => {
    const redux = {
      ...corporation(98530454, "Redux."),
      introduction: "Come for the **losses**<script>alert(1)</script>",
    };
    const html = await render(CorporationsSlider, { corporations: [redux] });
    expect(html).not.toContain("/images/corporations/fleet/ceos.png");
    for (const art of ["ceo", "co-ceo", "crow", "rokh", "retri"]) {
      expect(html).toContain(`/images/corporations/redux/${art}.webp`);
    }
    // LEXER is the CEO, Cognac the co-CEO.
    expect(html).toMatch(/aria-label="Show the CEO of Redux\."[^>]*character_id=185057989/);
    expect(html).toMatch(/aria-label="Show the co-CEO of Redux\."[^>]*character_id=729045663/);
    expect(html).toContain("<strong>losses</strong>");
    expect(html).not.toContain("alert(1)");
  });

  test("leaves the text out when Redux. has no headline", async () => {
    const html = await render(CorporationsSlider, { corporations: [corporation(98530454, "Redux.")] });
    expect(html).toContain("/images/corporations/redux/ceo.webp");
    expect(html).not.toContain("Reship!");
  });

  test("shows the tagline under the name, the timezones beside it, and no pilot counts", async () => {
    const html = await render(CorporationsSlider, {
      corporations: [
        { ...corporations[0], tagline: "Casual PvP", prime_timezones: ["EU", "US"], human_count: 161 },
        corporations[1],
      ],
    });
    expect(html).toMatch(/<\/h2>[\s\S]*?<p class="\[ tagline \]"[^>]*>\s*<span[^>]*>Casual PvP<\/span>\s*<span class="\[ timezones \]"[^>]*>EU · US<\/span>\s*<\/p>/);
    expect(html.match(/class="\[ tagline \]"/g)).toHaveLength(1);
    expect(html.match(/\[ timezones \]/g)).toHaveLength(1);
    expect(html).not.toContain("161");
  });

  describe("a corporation on trial", () => {
    const text = (html: string) => html.replace(/<[^>]*>/g, "").replace(/\s+/g, " ").trim();
    const trial = { ...corporation(98000104, "Trial Corp"), trial: true, member_count: 900 };
    const slide_tagline = (html: string) => {
      const slide = html.slice(html.indexOf('data-hash="Trial_Corp"'), html.indexOf('data-hash="Minmatar_Fleet_Associates"'));
      return text(slide.match(/<p class="\[ tagline \]"[^>]*>[\s\S]*?<\/p>/)?.[0] ?? "");
    };
    test("says On trial under its name, with or without a tagline", async () => {
      const html = await render(CorporationsSlider, { corporations: [...corporations, trial] });
      expect(slide_tagline(html)).toBe("On trial");
      const with_tagline = await render(CorporationsSlider, {
        corporations: [...corporations, { ...trial, tagline: "Weekend PvP" }],
      });
      expect(slide_tagline(with_tagline)).toBe("Weekend PvP · On trial");
      expect(html.match(/On trial/g)).toHaveLength(1);
    });

    test("shows its timezones after On trial", async () => {
      const html = await render(CorporationsSlider, { corporations: [...corporations, { ...trial, prime_timezones: ["EU"] }] });
      expect(slide_tagline(html)).toBe("On trial EU");
    });

    test("leaves no Trial when nobody is on trial", async () => {
      const html = await render(CorporationsSlider, { corporations });
      expect(html).not.toMatch(/\btrial\b/i);
    });
  });

  test("offers the quiz once, and Bring your corporation only to members", async () => {
    const visitor = await render(CorporationsSlider, { corporations });
    expect(visitor.match(/href="\/alliance\/corporations\/quiz\/"/g)).toHaveLength(1);
    expect(visitor).not.toContain("Bring your corporation");
    const member = await render(CorporationsSlider, { corporations, can_bring: true });
    expect(member.match(/href="\/alliance\/corporations\/associates\/bring\/"/g)).toHaveLength(1);
  });

  test("shows five logos with the first slide's in the middle, and hides the rest", async () => {
    const many = Array.from({ length: 8 }, (_, i) => ({ ...corporation(98000200 + i, `Corp ${i}`), member_count: 100 - i }));
    const html = await render(CorporationsSlider, { corporations: many });
    const logos = [...html.matchAll(/<li data-index="(\d+)"( hidden)?/g)].map((match) => `${match[1]}${match[2] ? "-" : ""}`);
    // Eight corporations and the associates.
    expect(logos).toEqual(["7", "8", "0", "1", "2", "3-", "4-", "5-", "6-"]);
  });

  test("wraps around, so the arrows work on the first and last slide", async () => {
    const html = await render(CorporationsSlider, { corporations });
    expect(html).toMatch(/rewind(&#34;|&quot;|")\s*:\s*true/);
    expect(html).toContain('aria-label="Previous slide"');
    expect(html).toContain('x-on:click="go((active + 3) % 4)"');
    expect(html).toContain('x-on:click="go((active + 1) % 4)"');
  });

  test("doesn't reuse the corporations-list id of the grid inside a slide", async () => {
    const html = await render(CorporationsSlider, { corporations });
    expect(html).toContain('id="corporations-slider"');
    expect((html.match(/id="corporations-list"/g) ?? []).length).toBeLessThanOrEqual(1);
  });
});

describe("logo row on a corporation page", () => {
  const items = corporation_logo_items(
    [corporation(98000101, "Rattini Tribe"), corporation(98000102, "Soltech Armada")],
    (path) => path,
  );

  test("links every corporation's page and marks the one that is open", async () => {
    const html = await render(CorporationLogoRow, { items, selected: 1 });
    const links = [...html.matchAll(/<a[^>]*>/g)].map(([link]) => link).filter((link) => link.includes("corporation-logo"));
    expect(links).toHaveLength(2);
    expect(links[0]).toContain('href="/alliance/corporations/rattini-tribe/"');
    expect(links[0]).not.toContain("aria-current");
    expect(links[1]).toContain('aria-current="page"');
  });

  test("has arrows to the corporations beside it, round the ends", async () => {
    const three = corporation_logo_items(
      [corporation(1, "First Corp"), corporation(2, "Second Corp"), corporation(3, "Third Corp")],
      (path) => path,
    );
    const arrows = async (selected: number) =>
      ((await render(CorporationLogoRow, { items: three, selected })).match(/<a[^>]*aria-label="[^"]*: [^"]*"[^>]*>/g) ?? [])
        .map((link) => link.match(/corporations\/([a-z-]+)\//)?.[1]);
    expect(await arrows(0)).toEqual(["third-corp", "second-corp"]);
    expect(await arrows(2)).toEqual(["second-corp", "first-corp"]);
    // An associate's page: the row doesn't have it.
    expect(await arrows(-1)).toEqual(["third-corp", "first-corp"]);
  });

  test("shows five of many, with this one in the middle", async () => {
    const many = corporation_logo_items(Array.from({ length: 9 }, (_, i) => corporation(i + 1, `Corp ${i}`)), (path) => path);
    const html = await render(CorporationLogoRow, { items: many, selected: 0 });
    expect([...html.matchAll(/<li data-index="(\d+)"/g)].map((match) => Number(match[1]))).toEqual([7, 8, 0, 1, 2]);
  });

  test("marks nothing on the page of a corporation that isn't in the row", async () => {
    const html = await render(CorporationLogoRow, { items, selected: -1 });
    expect(html).not.toContain("aria-current");
  });
});

describe("the start of About", () => {
  const info = { introduction: "The headline", human_count: 1161, member_count: 2338 };

  test("opens with the biography and doesn't repeat the slide's text", async () => {
    const html = await render(CorporationAboutIntro, { corporation: info, biography: "How it began" });
    expect(html).toContain("How it began");
    expect(html).not.toContain("The headline");
    expect(html).toContain("1,161");
  });

  test("keeps the headline when there is no biography", async () => {
    const html = await render(CorporationAboutIntro, { corporation: info });
    expect(html).toContain("The headline");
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
    expect(html).toContain("Decided Fri 30 Oct");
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
