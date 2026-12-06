import { expect, test } from "vitest";
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import Picture from "@components/blocks/Picture.astro";
import CharacterPicture from "@components/blocks/CharacterPicture.astro";
import ItemPicture from "@components/blocks/ItemPicture.astro";
import {
  fallback_image_url,
  get_corporation_logo,
  get_item_icon,
  get_player_icon,
  get_type_render,
} from "@helpers/eve_image";

// Issue #3413: portraits and item icons rendered as blank squares when the
// image failed to load. Every image-server picture now carries a stand-in.
test("a portrait falls back to EVE's default silhouette at the same size", () => {
  expect(fallback_image_url(get_player_icon(92532405, 512))).toBe(get_player_icon(1, 512));
});

test("the default silhouette has no further fallback", () => {
  expect(fallback_image_url(get_player_icon(1, 64))).toBeUndefined();
});

test("a type icon falls back to its render, never below the render minimum", () => {
  expect(fallback_image_url(get_item_icon(81047, 64))).toBe(get_type_render(81047, 64));
  expect(fallback_image_url(get_item_icon(81047, 32))).toBe(get_type_render(81047, 64));
});

test("a render falls back to the type icon", () => {
  expect(fallback_image_url(get_type_render(81008, 256))).toMatch(/types\/81008\/icon\?size=256$/);
});

test("logos and foreign URLs have no stand-in", () => {
  expect(fallback_image_url(get_corporation_logo(98000001, 32))).toBeUndefined();
  expect(fallback_image_url("https://example.com/a.png")).toBeUndefined();
});

test("CharacterPicture and ItemPicture render an onerror stand-in", async () => {
  const container = await AstroContainer.create();
  const portrait = await container.renderToString(CharacterPicture, {
    props: { character_id: 92532405, character_name: "x", icon_quality: 512 },
  });
  expect(portrait).toContain("onerror=");
  expect(portrait).toContain("characters/1/portrait?size=512");

  const item = await container.renderToString(ItemPicture, { props: { item_id: 81047 } });
  expect(item).toContain("types/81047/render?size=64");
});

test("an explicit placeholder still wins over the stand-in", async () => {
  const container = await AstroContainer.create();
  const html = await container.renderToString(Picture, {
    props: { src: get_player_icon(5, 64), placeholder: "/own.png" },
  });
  expect(html).toContain("/own.png");
  expect(html).not.toContain("characters/1/portrait");
});
