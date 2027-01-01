// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
//
// Account → Discord: a pilot with no characters is told to add one instead of
// seeing an empty row, and a Discord outage during Refresh Discord roles says
// they weren't updated instead of "HTTP error! Status — 500" (#3453).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const get_discord_nickname = vi.fn()
vi.mock('@helpers/api.minmatar.org/authentication', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/authentication')>()),
    get_discord_nickname: (...args: unknown[]) => get_discord_nickname(...args),
}))

import NicknamePartial from '@/pages/partials/discord_nickname_component.astro'
import RefreshRolesPartial from '@/pages/partials/refresh_discord_roles_component.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`

async function render(component: any, url: string, method = 'GET') {
    const container = await AstroContainer.create()
    return container.renderToString(component, {
        request: new Request(url, { method, headers: { cookie: AUTH } }),
    })
}

beforeEach(() => {
    get_discord_nickname.mockReset()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
})

test('no characters: the nickname row says to add one', async () => {
    get_discord_nickname.mockResolvedValue({ character_id: null, options: [] })

    const html = await render(NicknamePartial, 'http://localhost/partials/discord_nickname_component/')

    expect(html).toContain('Add a character first.')
    expect(html).not.toContain('id="discord-nickname"')
})

test('with characters: the picker shows and no hint', async () => {
    get_discord_nickname.mockResolvedValue({ character_id: null, options: [{ character_id: 2001, nickname: '[RAT] Pilot' }] })

    const html = await render(NicknamePartial, 'http://localhost/partials/discord_nickname_component/')

    expect(html).toContain('id="discord-nickname"')
    expect(html).not.toContain('Add a character first.')
})

test("a Discord outage says the roles weren't updated, not the status code", async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(
        JSON.stringify({ detail: "Discord didn't answer, try again in a minute." }),
        { status: 502 },
    )))

    const container = await AstroContainer.create()
    const response = await container.renderToResponse(RefreshRolesPartial as any, {
        request: new Request('http://localhost/partials/refresh_discord_roles_component/?is_friend=false', { method: 'POST', headers: { cookie: AUTH } }),
    })
    const said = response.headers.get('HX-Trigger')
    vi.unstubAllGlobals()

    expect(said).toContain("Your roles weren't updated")
    expect(said).toContain('Try again')
    expect(said).not.toContain('Status')
})
