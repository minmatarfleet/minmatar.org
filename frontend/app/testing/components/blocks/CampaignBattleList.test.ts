import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import CampaignBattleList from "@components/blocks/CampaignBattleList.astro";
import { battle_sections } from "@helpers/campaign_battles";
import { battle_days, battle_major, battles_redesign } from "../../../rust/fixtures/features/campaigns";

async function render() {
  const container = await AstroContainer.create();
  return container.renderToString(CampaignBattleList, {
    props: { sections: battle_sections(battles_redesign, battle_days), largest_isk: battle_major.isk_ours, campaign_slug: "war" },
  });
}

test("Each row says how many pilots with a space, as the board does", async () => {
  const html = await render();
  const pilots = [...html.matchAll(/campaign-battle-odds__pilots[^>]*>([\s\S]*?)<\/span>/g)]
    .map((match) => match[1].replace(/<[^>]+>/g, "").trim());

  expect(pilots.length).toBeGreaterThan(0);
  for (const text of pilots) expect(text).toMatch(/^[\d,]+ pilots$/);
});

test("Only battles across systems get a +N that opens them", async () => {
  const html = await render();
  const across = battles_redesign.filter((battle) => (battle.systems ?? []).length > 1).length;

  expect(across).toBeGreaterThan(0);
  expect(html.match(/<button[^>]*class="[^"]*campaign-battle__more/g) ?? []).toHaveLength(across);
});

test("Each battle's View opens its report, or makes it on first open", async () => {
  const html = await render();

  expect(html).toContain('href="/brs/k3x9q2/"');
  expect(html).toContain('href="/campaigns/war/battles/22/report/"');
  expect(html).not.toContain("br.evetools");
});
