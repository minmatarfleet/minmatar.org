// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
// Settings › Discord with other corporations in the setup (#4236).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const get_settings = vi.fn()
const save_roles = vi.fn()
const addable = vi.fn()
const add = vi.fn()
const answer = vi.fn()
vi.mock('@helpers/api.minmatar.org/corporations', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/corporations')>()),
    get_corporation_discord: (...args: unknown[]) => get_settings(...args),
    save_corporation_discord_roles: (...args: unknown[]) => save_roles(...args),
    get_discord_addable_corporations: (...args: unknown[]) => addable(...args),
    add_discord_corporation: (...args: unknown[]) => add(...args),
    answer_discord_offer: (...args: unknown[]) => answer(...args),
}))

import { DiscordRoleError } from '@helpers/api.minmatar.org/corporations'
import Settings from '@/pages/partials/corporation_discord_component.astro'
import AddPopUp from '@/pages/partials/corporation_discord_add_component.astro'
import { ADDED_CORPORATIONS, corporation_discord_settings } from '../../rust/fixtures/features/corporation-discord'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'ceo' }).encode()
const [FOUNDRY] = ADDED_CORPORATIONS
const OFFER = { id: 7, guild_name: 'Cinder Public', role_name: 'Foundry', from_corporation: { corporation_id: 98000001, name: 'Cinder Vanguard', ticker: 'CNDR' } }

async function respond(page: typeof Settings, name: string, form?: Record<string, string>) {
    const container = await AstroContainer.create()
    const body = form ? new FormData() : undefined
    for (const [key, value] of Object.entries(form ?? {})) body?.append(key, value)
    const response = await container.renderToResponse(page, {
        request: new Request(`http://localhost:4321/partials/${name}/?corporation_id=98000001`, {
            method: form ? 'POST' : 'GET',
            headers: { cookie: `auth_token=${AUTH_TOKEN}` },
            body,
        }),
    })
    return { html: await response.text(), trigger: response.headers.get('HX-Trigger') ?? '' }
}
const section = (form?: Record<string, string>) => respond(Settings, 'corporation_discord_component', form)
const pop_up = () => respond(AddPopUp, 'corporation_discord_add_component')

beforeEach(() => {
    for (const mock of [get_settings, save_roles, addable, add, answer]) mock.mockReset()
    get_settings.mockResolvedValue(corporation_discord_settings())
})

test('on its own, a corporation reads as before', async () => {
    const { html } = await section()
    expect(html).toContain('Pilots in your corporation')
    expect(html).toContain('Anyone on the server who isn’t in the corporation')
    expect(html).toContain('Your members')
    expect(html).not.toContain('name="added_corporation"')
})

test('an added corporation is a row, and the rules name them all', async () => {
    get_settings.mockResolvedValue(corporation_discord_settings({ added_corporations: ADDED_CORPORATIONS }))
    const { html } = await section()
    expect(html).toContain('Pilots in the corporations below')
    expect(html).toContain('isn’t in one of these corporations')
    expect(html).toContain('Cinder Vanguard’s CEO and directors')
    expect(html).toContain(`name="corporation_role_${FOUNDRY.corporation_id}"`)
    expect(html).toContain('Waiting for them to accept')
})

test('one still waiting does not change who can join', async () => {
    get_settings.mockResolvedValue(corporation_discord_settings({ added_corporations: [{ ...FOUNDRY, accepted: false, counts: false }] }))
    expect((await section()).html).toContain('Pilots in your corporation')
})

test('one that left the alliance says so and no longer counts', async () => {
    get_settings.mockResolvedValue(corporation_discord_settings({ added_corporations: [{ ...FOUNDRY, counts: false }] }))
    const { html } = await section()
    expect(html).toContain('Left the alliance, so they don’t count')
    expect(html).toContain('Pilots in your corporation')
})

test('saving posts each row, and only a dropped one is removed', async () => {
    await section({ action: 'save_access', role_member: '1', added_corporation: '98000002', corporation_role_98000002: '3' })
    expect(save_roles.mock.calls[0][4]).toEqual([{ corporation_id: 98000002, role_id: '3', remove: false }])
    await section({ action: 'save_access', role_member: '1', added_corporation: '98000002', corporation_remove_98000002: '1' })
    expect(save_roles.mock.calls[1][4]).toEqual([{ corporation_id: 98000002, role_id: null, remove: true }])
})

test('adding says whether the other corporation was asked', async () => {
    const form = { action: 'add_corporation', added_corporation_id: '98000002', added_role_id: '3' }
    add.mockResolvedValue({ added_corporations: [{ ...FOUNDRY, accepted: false, counts: false }] })
    expect((await section(form)).trigger).toContain('Cinder Foundry asked to accept')
    expect(add).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, 98000002, '3')
    add.mockResolvedValue({ added_corporations: [FOUNDRY] })
    expect((await section(form)).trigger).toContain('Cinder Foundry added')
})

test('a refused add says why and keeps the section', async () => {
    add.mockRejectedValue(new DiscordRoleError('duplicate_role'))
    const { html, trigger } = await section({ action: 'add_corporation', added_corporation_id: '98000002', added_role_id: '3' })
    expect(html).toContain('Each row needs its own role.')
    expect(html).toContain('Who can join')
    expect(trigger).toBe('')
})

test('the added corporation sees the offer and answers it', async () => {
    get_settings.mockResolvedValue(corporation_discord_settings({ offers: [OFFER] }))
    const { html } = await section()
    expect(html).toContain('Cinder Vanguard added you to its Discord')
    expect(html).toContain('Your pilots get the Foundry role there.')
    expect(html).toContain('Needs attention')
    // Answering reloads the section, so it waits while something here isn't saved.
    expect(html).toContain("editing !== 'offer'")

    await section({ action: 'accept_offer', offer_id: '7' })
    expect(answer).toHaveBeenLastCalledWith(AUTH_TOKEN, 98000001, 7, true)
    expect((await section({ action: 'decline_offer', offer_id: '7' })).trigger).toContain('Declined')
    expect(answer).toHaveBeenLastCalledWith(AUTH_TOKEN, 98000001, 7, false)
})

test('an offer someone answered already says so', async () => {
    answer.mockRejectedValue(new DiscordRoleError('offer_gone'))
    expect((await section({ action: 'accept_offer', offer_id: '7' })).html).toContain('someone already answered')
})

test('the pop-up offers only the roles no row uses', async () => {
    get_settings.mockResolvedValue(corporation_discord_settings({ added_corporations: [FOUNDRY] }))
    addable.mockResolvedValue([{ corporation_id: 98000003, name: 'Cinder Haulage', ticker: 'HAUL', leads: false }])
    const { html } = await pop_up()
    expect(html).toContain('Cinder Haulage')
    expect(html).toContain('>Hauler</option>')
    expect(html).not.toContain('>Foundry</option>')
    expect(html).not.toContain('>Vanguard</option>')
})

test('the pop-up says when every corporation is here', async () => {
    addable.mockResolvedValue([])
    expect((await pop_up()).html).toContain('is already here')
})
