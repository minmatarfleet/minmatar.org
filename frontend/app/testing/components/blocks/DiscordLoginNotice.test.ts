import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import DiscordLoginNotice from "@components/blocks/DiscordLoginNotice.astro";
import { get_discord_oauth_login_action, get_discord_oauth_redirect_url, get_discord_oauth_start_url, get_friend_auth_url } from "@helpers/env";

const render = async (props = {}) => (await AstroContainer.create()).renderToString(DiscordLoginNotice, { props });

test("sign-in starts on this site, which adds the state before the backend login", () => {
    const action = get_discord_oauth_login_action();
    const redirect = get_discord_oauth_redirect_url();

    expect(action.endsWith("/api/users/login")).toBe(true);
    expect(redirect.endsWith("/auth/login")).toBe(true);
    expect(get_discord_oauth_start_url()).toBe("/auth/start");
    expect(get_friend_auth_url()).toBe("/auth/start?flow=friend");
});

test("sign in is one button that works without Alpine, with no checkbox and no Cancel", async () => {
    const html = await render();
    const buttons = html.match(/<button[^>]*>/g) ?? [];

    expect(html).toContain('method="get"');
    expect(html.match(/<form[^>]*\saction="([^"]*)"/)?.[1]).toBe("/auth/start");
    expect(buttons).toHaveLength(1);
    expect(buttons[0]).toContain('type="submit"');
    expect(buttons[0]).not.toContain("disabled");
    expect(html).not.toContain("<input");
    expect(html).not.toContain("login_cancelled");
    expect(html).toContain("Leaving our Discord server deletes your account.");
    expect(html).toContain('href="/legal/terms/"');
    expect(html).toContain('href="/legal/privacy/"');
    expect(html).not.toContain('role="alert"');
});

test("continuing is remembered before login_continued goes out, so analytics can't block it", async () => {
    const onsubmit = (await render()).match(/onsubmit="([^"]*)"/)?.[1] ?? "";

    expect(onsubmit).toContain("discord_login_notice_accepted");
    expect(onsubmit).toContain("sendBeacon");
    expect(onsubmit.indexOf("discord_login_notice_accepted")).toBeLessThan(onsubmit.indexOf("login_continued"));
});

test("signing in to apply names the corporation, as text", async () => {
    const html = await render({ corporation: { corporation_id: 98, corporation_name: "$& <b>Tribe</b>" } });

    expect(html).toContain("Sign in to apply to $&amp; &lt;b&gt;Tribe&lt;/b&gt;");
    expect(html).toContain("/corporations/98/logo");
});

test("a failed sign-in says so above the same button", async () => {
    const html = await render({ error: "Discord didn’t sign you in. Try again." });

    expect(html).toMatch(/role="alert"[^>]*>Discord didn’t sign you in\. Try again\./);
    expect(html).toContain('action="/auth/start"');
});
