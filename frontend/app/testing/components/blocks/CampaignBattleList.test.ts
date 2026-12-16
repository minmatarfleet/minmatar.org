import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import CampaignBattleList from "@components/blocks/CampaignBattleList.astro";
import { battle_sections } from "@helpers/campaign_battles";
import { battle_days, battle_major, battles_redesign } from "../../../rust/fixtures/features/campaigns";

async function render() {
  const container = await AstroContainer.create();
  return container.renderToString(CampaignBattleList, {
    props: { sections: battle_sections(battles_redesign, battle_days), largest_isk: battle_major.isk_ours },
  });
}

test("Each row says how many pilots with a space, as the board does", async () => {
  const html = await render();
  const pilots = [...html.matchAll(/campaign-battle-odds__pilots[^>]*>([\s\S]*?)<\/span>/g)]
    .map((match) => match[1].replace(/<[^>]+>/g, "").trim());

  expect(pilots.length).toBeGreaterThan(0);
  for (const text of pilots) expect(text).toMatch(/^[\d,]+ pilots$/);
});

test("Only battles across systems get the expand arrow", async () => {
  const html = await render();
  const across = battles_redesign.filter((battle) => (battle.systems ?? []).length > 1).length;

  expect(across).toBeGreaterThan(0);
  expect(html.match(/class="[^"]*campaign-battle__toggle/g) ?? []).toHaveLength(across);
});
