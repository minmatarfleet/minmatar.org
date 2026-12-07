// A training POST with no form body re-renders the panel instead of a 500
// (#3450, FLT-21).
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/api.minmatar.org/training", () => ({
  add_training_goal: vi.fn(async () => null),
  get_training_character: vi.fn(),
  get_training_overview: vi.fn(async () => Promise.reject(new Error("not under test"))),
  move_training_character: vi.fn(),
  remove_training_goal: vi.fn(),
  set_not_for_fleets: vi.fn(),
  update_training_goal: vi.fn(),
}));

import Partial from "../../../src/pages/partials/training_component.astro";
import { add_training_goal } from "@helpers/api.minmatar.org/training";

test("a POST with no form body still saves and re-renders", async () => {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Partial, {
    request: new Request(
      "http://localhost/partials/training_component/?mode=add_goal&character_id=5&fitting_id=9",
      { method: "POST" },
    ),
  });
  expect(response.status).toBe(200);
  expect(add_training_goal).toHaveBeenCalledWith("token", 5, 9);
  expect(await response.text()).toContain('id="training"');
});
