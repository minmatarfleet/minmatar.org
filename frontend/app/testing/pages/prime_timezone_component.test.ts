// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// A pilot changes their declared timezone from Account → Settings → Discord at any time,
// not only while the "set your timezone" task is open (#3453).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const get_current_player = vi.fn()
const update_prime_time = vi.fn()
vi.mock('@helpers/api.minmatar.org/players', () => ({
    get_current_player: (...args: unknown[]) => get_current_player(...args),
    update_prime_time: (...args: unknown[]) => update_prime_time(...args),
}))

import Partial from '@/pages/partials/prime_timezone_component.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`
const ROW_URL = 'http://localhost/partials/prime_timezone_component/?row=1'

async function render(url = ROW_URL, init: RequestInit = {}) {
    const container = await AstroContainer.create()
    return container.renderToResponse(Partial, {
        request: new Request(url, { ...init, headers: { cookie: AUTH, ...(init.headers ?? {}) } }),
    })
}

beforeEach(() => {
    get_current_player.mockReset()
    update_prime_time.mockReset()
    vi.spyOn(console, 'log').mockImplementation(() => {})
})

test('a pilot who already set a timezone sees it selected and can change it', async () => {
    get_current_player.mockResolvedValue({ id: 1, nickname: 'Rat Pilot', prime_time: 'EU' })

    const html = await (await render()).text()

    expect(html).toMatch(/<option value="EU" selected/)
    expect(html).toContain('hx-patch="/partials/prime_timezone_component?nickname=Rat+Pilot&amp;row=1"')
    // The settings row has its own description.
    expect(html).not.toContain('which time zone you’re most active in')
})

test('saving shows Saved and keeps the row layout', async () => {
    get_current_player.mockResolvedValue({ id: 1, nickname: 'Rat Pilot', prime_time: 'US' })
    update_prime_time.mockResolvedValue(true)

    const html = await (await render(
        'http://localhost/partials/prime_timezone_component/?nickname=Rat+Pilot&row=1',
        {
            method: 'PATCH',
            body: new URLSearchParams({ 'prime-time': 'US' }),
            headers: { 'content-type': 'application/x-www-form-urlencoded' },
        },
    )).text()

    expect(update_prime_time).toHaveBeenCalledWith(expect.any(String), 'US', 'Rat Pilot')
    expect(html).toContain('role="status"')
    expect(html).toContain('Saved')
    expect(html).toMatch(/<option value="US" selected/)
})

test('the task card keeps its description and shows no Saved before a save', async () => {
    get_current_player.mockResolvedValue({ id: 1, nickname: 'Rat Pilot', prime_time: null })

    const html = await (await render('http://localhost/partials/prime_timezone_component/?nickname=Rat+Pilot')).text()

    expect(html).toContain('which time zone you’re most active in')
    expect(html).not.toContain('role="status"')
})

test('Account → Settings → Discord offers the timezone row', () => {
    const page = readFileSync(fileURLToPath(new URL('../../src/pages/partials/account_settings_component.astro', import.meta.url)), 'utf8')

    expect(page).toContain("translatePath('/partials/prime_timezone_component/')}?row=1")
    expect(page).toContain("title={t('account.timezone')}")
})

test('a pilot with no characters is told to add one in the row', async () => {
    get_current_player.mockRejectedValue(new Error('No player found for current user', { cause: 404 }))

    const response = await render()

    expect(response.status).toBe(200)
    expect(await response.text()).toContain('Add a character first.')
})
