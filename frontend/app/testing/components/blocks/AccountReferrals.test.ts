import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import AccountReferrals from "@components/blocks/AccountReferrals.astro";

async function render(stats: object[]) {
  const container = await AstroContainer.create();
  return new DOMParser().parseFromString(await container.renderToString(AccountReferrals, { props: { stats } }), "text/html");
}

test("lists each page with its type and views, and the total", async () => {
  const doc = await render([
    { title: "AC Rifter", type: "Fit", count: 9, target: "/ships/fittings/normal/12/" },
    { title: "Fleet", count: 2 },
  ]);
  const rows = [...doc.querySelectorAll('[role="listitem"]')];

  expect(rows.map((row) => row.textContent!.replace(/\s+/g, " ").trim())).toEqual(["AC Rifter Fit Views: 9", "Fleet Views: 2"]);
  expect(rows[0].querySelector("a")!.getAttribute("href")).toBe("/ships/fittings/normal/12/");
  expect(rows[1].querySelector("a")).toBeNull();
  expect(doc.querySelector(".account-referrals__total-number")!.textContent).toBe("11");
});

test("the code to copy is gone; without views it says so", async () => {
  const doc = await render([]);

  expect(doc.querySelector("button")).toBeNull();
  expect(doc.body?.textContent ?? doc.textContent).toContain("No views yet");
});
