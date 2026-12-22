import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import DiscordLoginNotice from "@components/blocks/DiscordLoginNotice.astro";
import AuthInit from "../../../src/pages/redirects/auth_init.astro";
import { LOGIN_NOTICE_ACCEPTED_VALUE } from "@helpers/login_notice";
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

test("the sign-in screen has the pilot confirm they are 18 and accept the terms", async () => {
    const result = await render();

    expect(result).toContain("By continuing you confirm you are 18 or older and accept our");
    expect(result).toMatch(/<a[^>]*href="\/legal\/terms\/"[^>]*>terms<\/a>/);
    expect(result).toMatch(/<a[^>]*href="\/legal\/privacy\/"[^>]*>privacy policy<\/a>/);
});

test("continuing stores the terms version, and only that version skips the screen", async () => {
    const container = await AstroContainer.create();
    const notice = await container.renderToString(DiscordLoginNotice);
    const onsubmit = notice.match(/onsubmit="([^"]*)"/)?.[1] ?? "";
    const page = await container.renderToString(AuthInit, { request: new Request("http://localhost/redirects/auth_init") });
    const skip_script = page.match(/<script>[\s\S]*?window\.location\.replace[\s\S]*?<\/script>/)?.[0] ?? "";

    // A browser that stored "1" under the earlier terms sees the screen again.
    expect(LOGIN_NOTICE_ACCEPTED_VALUE).not.toBe("1");
    expect(onsubmit).toContain(`&quot;${LOGIN_NOTICE_ACCEPTED_VALUE}&quot;`);
    expect(skip_script).toContain(`const DISCORD_LOGIN_NOTICE_ACCEPTED_VALUE = "${LOGIN_NOTICE_ACCEPTED_VALUE}"`);
    expect(skip_script).toContain("=== DISCORD_LOGIN_NOTICE_ACCEPTED_VALUE");
});

test("the sign-in screen does not promise that leaving deletes all data", async () => {
    const result = await render();

    expect(result).toContain("Leaving our Discord server deletes your account.");
    expect(result).not.toMatch(/all data/i);
});
