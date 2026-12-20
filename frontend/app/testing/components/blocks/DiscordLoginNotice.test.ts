import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import DiscordLoginNotice from "@components/blocks/DiscordLoginNotice.astro";
import { get_discord_oauth_login_action, get_discord_oauth_redirect_url, get_discord_oauth_start_url, get_friend_auth_url } from "@helpers/env";

test("sign-in starts on this site, which adds the state before the backend login", () => {
    const action = get_discord_oauth_login_action();
    const redirect = get_discord_oauth_redirect_url();

    expect(action.endsWith("/api/users/login")).toBe(true);
    expect(redirect.endsWith("/auth/login")).toBe(true);
    expect(get_discord_oauth_start_url()).toBe("/auth/start");
    expect(get_friend_auth_url()).toBe("/auth/start?flow=friend");
});

test("discord login notice submits without waiting for Alpine", async () => {
    const container = await AstroContainer.create();
    const result = await container.renderToString(DiscordLoginNotice);
    const action = result.match(/<form[^>]*\saction="([^"]*)"/)?.[1] ?? "";
    const submit = result.match(/<button type="submit"[^>]*>/)?.[0] ?? "";

    expect(result).toContain('method="get"');
    expect(action).toBe("/auth/start");
    expect(result).toContain('id="discord-login-notice-leave-checkbox"');
    expect(result).toContain("required");
    expect(submit).toContain('type="submit"');
    expect(submit).not.toContain("disabled");
    expect(result).toContain("discord_login_notice_accepted");
    expect(result).not.toContain("accept_notice");
    expect(result).not.toContain("x-bind:disabled");
    expect(result).not.toContain("removeAttribute");
});

test("discord login notice explains the checkbox without disabling Continue", async () => {
    const container = await AstroContainer.create();
    const result = await container.renderToString(DiscordLoginNotice);
    const submit = result.match(/<button type="submit"[^>]*>/)?.[0] ?? "";
    const cancel = result.match(/<a href="\/"[^>]*>/)?.[0] ?? "";
    const onsubmit = result.match(/onsubmit="([^"]*)"/)?.[1] ?? "";

    expect(result).toContain('id="discord-login-notice-hint"');
    expect(submit).toContain('aria-describedby="discord-login-notice-hint"');
    expect(submit).not.toContain("disabled");
    // Acceptance is stored before the analytics call, which can never block the submit.
    expect(onsubmit.indexOf("discord_login_notice_accepted")).toBeLessThan(onsubmit.indexOf("login_continued"));
    expect(onsubmit).toContain("sendBeacon");
    expect(cancel).toContain("login_cancelled");
});
