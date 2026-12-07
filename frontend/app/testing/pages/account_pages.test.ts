import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "vitest";
import { ui } from "@i18n/ui";

const read = (path: string) =>
  readFileSync(resolve(__dirname, "../../src", path), "utf8");

test("the character roles page leads back to Account, not Learning (#3418)", () => {
  const page = read("pages/account/tags/[character_id].astro");

  expect(page).toContain("translatePath('/account/')");
  expect(page).toContain("t('account.tags.back')");
  expect(page).not.toContain("learning_center.back");
  expect(ui.en["account.tags.back"]).toBe("Back to Account");
});

test("on phones Logout is a row in the Account tab, not the sticky bottom action (#3418)", () => {
  const page = read("pages/account.astro");

  // PageActions moves its slot into the sticky phone bar below xl.
  expect(page).not.toContain("<PageActions>");
  expect(page).toContain('<div class="[ hidden! xl:flex! ]">');
  expect(page).toMatch(/<SettingRow\s+class="\[ xl:hidden! \]"\s+title=\{t\('logout'\)\}/);
});

test("the campaign characters page has no lone Campaigns button in the header (#3418)", () => {
  const page = read("pages/account/campaigns.astro");

  expect(page).not.toContain("<Button");
  expect(page).toContain("t('campaigns.readiness.see_campaigns')");
});
