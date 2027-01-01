import { afterEach, expect, it, vi } from 'vitest'
import {
    DiscordRoleError,
    add_discord_corporation,
    answer_discord_offer,
    get_discord_addable_corporations,
    save_corporation_discord_roles,
} from '@helpers/api.minmatar.org/corporations'

// The calls behind other corporations in a Discord setup (#4236).

function answer(status: number, body: unknown) {
    const fetch = vi.fn().mockResolvedValue(new Response(typeof body === 'string' ? body : JSON.stringify(body), { status }))
    vi.stubGlobal('fetch', fetch)
    return () => ({ url: String(fetch.mock.calls[0][0]), method: fetch.mock.calls[0][1].method, body: JSON.parse(fetch.mock.calls[0][1].body ?? 'null') })
}

afterEach(() => vi.unstubAllGlobals())

it('reads who can be added', async () => {
    const sent = answer(200, [{ corporation_id: 2, name: 'Cinder Foundry', ticker: 'FNDRY', leads: false }])
    expect((await get_discord_addable_corporations('token', 1))[0].name).toBe('Cinder Foundry')
    expect(sent().url).toContain('/corporations/1/discord/corporations')
})

it('adds one with its role', async () => {
    const sent = answer(200, { added_corporations: [] })
    await add_discord_corporation('token', 1, 2, '3')
    expect(sent()).toMatchObject({ method: 'POST', body: { corporation_id: 2, role_id: '3' } })
})

it('answers an offer', async () => {
    const sent = answer(200, { offers: [] })
    await answer_discord_offer('token', 1, 7, false)
    expect(sent().url).toContain('/corporations/1/discord/offers/7')
    expect(sent().body).toEqual({ accept: false })
})

it('throws the reason for a refusal, even without one', async () => {
    answer(400, { detail: 'duplicate_role' })
    await expect(add_discord_corporation('token', 1, 2, '3')).rejects.toEqual(new DiscordRoleError('duplicate_role'))
    answer(400, 'not json')
    await expect(add_discord_corporation('token', 1, 2, '3')).rejects.toEqual(new DiscordRoleError('invalid'))
})

it('saves the added corporations with the roles', async () => {
    const sent = answer(200, {})
    const row = { corporation_id: 2, role_id: null, remove: true }
    await save_corporation_discord_roles('token', 1, [], true, [row])
    expect(sent()).toMatchObject({ method: 'PUT', body: { mappings: [], strip_on_leave: true, corporations: [row] } })
})
