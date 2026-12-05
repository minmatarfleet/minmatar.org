// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const get_training_overview = vi.fn();
vi.mock("@helpers/api.minmatar.org/training", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/training")>()),
  get_training_overview: (...args: unknown[]) => get_training_overview(...args),
}));
const get_primary_characters = vi.fn();
vi.mock("@helpers/api.minmatar.org/characters", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/characters")>()),
  get_primary_characters: (...args: unknown[]) => get_primary_characters(...args),
}));

import Prefill from "@/pages/partials/corporation_application_prefill_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "pilot" }).encode();

async function render(part: string) {
  const container = await AstroContainer.create();
  return container.renderToString(Prefill, {
    request: new Request(`http://localhost:4321/partials/corporation_application_prefill_component/?part=${part}`, {
      headers: { cookie: `auth_token=${AUTH_TOKEN}` },
    }),
  });
}

const character = (skill_points: number) => ({ skill_points });
const overview = (academy: boolean, skill_points: number, seats: number) => ({
  accounts: [{ number: 1, characters: [character(skill_points)] }],
  unplaced: [],
  bring: {
    academy,
    seats: 1,
    columns: [],
    doctrines: [{ doctrine_id: 1, name: "Hurricane Fleet", strategic: false, ship_type_id: 1, seats, cells: [] }],
  },
});

beforeEach(() => {
  get_training_overview.mockReset();
  get_primary_characters.mockReset();
});

test("ready doctrines list what recruiters will see", async () => {
  get_training_overview.mockResolvedValue(overview(false, 5_000_000, 2));
  const html = await render("doctrines");
  expect(html).toContain("Hurricane Fleet · 2");
  expect(html).not.toContain("Academy fits");
});

test("an Academy main is told the count is against Academy fits", async () => {
  get_training_overview.mockResolvedValue(overview(true, 5_000_000, 1));
  const html = await render("doctrines");
  expect(html).toContain("Academy fits");
});

test("no skills read yet says nothing rather than none ready", async () => {
  get_training_overview.mockResolvedValue(overview(false, 0, 0));
  const html = await render("doctrines");
  expect(html).not.toContain("corp-app-readiness");
});

test("an overview error says nothing", async () => {
  get_training_overview.mockRejectedValue(new Error("502"));
  const html = await render("doctrines");
  expect(html).not.toContain("corp-app-readiness");
});

test("identity pre-fills the main and another alliance's name", async () => {
  get_primary_characters.mockResolvedValue({ character_name: "Vosk Arran", alliance_id: 1354830081, alliance_name: "Goonswarm Federation" });
  const html = await render("identity");
  expect(html).toContain('data-main="Vosk Arran"');
  expect(html).toContain('data-alliance="Goonswarm Federation"');
});

test("a Minmatar Fleet main gets no alliance pre-fill", async () => {
  get_primary_characters.mockResolvedValue({ character_name: "Vosk Arran", alliance_id: 99011978, alliance_name: "Minmatar Fleet Alliance" });
  const html = await render("identity");
  // An empty attribute renders bare; dataset.alliance reads "".
  expect(html).toMatch(/data-alliance(="")?\s+x-init/);
  expect(html).not.toContain("Minmatar Fleet Alliance");
});
