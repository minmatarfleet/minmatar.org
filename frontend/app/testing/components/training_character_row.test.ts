// The Training tab lists ships a pilot picked, not their skill queue in EVE, so
// a character with no ship picked must not read as having no skill in training.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { describe, expect, test } from "vitest";
import TrainingCharacterRow from "@components/blocks/TrainingCharacterRow.astro";
import { training_main, training_new } from "../../rust/fixtures/features/ships";

async function render(character: unknown) {
  const container = await AstroContainer.create();
  return container.renderToString(TrainingCharacterRow as never, { props: { character } });
}

describe("TrainingCharacterRow", () => {
  test("a character with no ship picked says so, not that nothing is in training", async () => {
    const html = await render(training_new);
    expect(html).toContain("No ship picked");
    expect(html).not.toContain("Nothing in training");
  });

  test("a character with picked ships shows how many are ready", async () => {
    const html = await render(training_main);
    expect(html).toContain("1 of 2 ready");
    expect(html).not.toContain("No ship picked");
  });
});
