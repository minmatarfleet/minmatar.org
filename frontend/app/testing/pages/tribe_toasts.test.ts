// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
// What the tribe pages say when something is done or fails (#4243): one toast, no pop-up, no line above the list.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import * as jose from 'jose'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => Object.fromEntries([
    'apply_to_group', 'leave_group', 'add_character_to_membership', 'delete_membership_character', 'get_tribe', 'get_tribe_group',
    'get_memberships', 'get_membership_characters_available', 'accept_invitation', 'decline_invitation', 'get_my_invitations',
    'volunteer_for_chief', 'withdraw_chief_volunteer', 'answer_chief_volunteer', 'get_chief_volunteers', 'set_chief', 'step_down_chief',
    'create_tribe', 'create_tribe_group', 'update_tribe', 'update_tribe_group', 'cancel_tribe_event', 'get_group_events',
    'decide_group_corporation_follow', 'get_group_corporation_follows', 'update_tribe_settings', 'set_chief_target', 'get_discord_channels',
    'deny_membership', 'delete_membership', 'approve_membership', 'get_tribe_discord', 'save_tribe_discord_roles', 'disconnect_tribe_discord',
].map((name) => [name, vi.fn()])))
const load_membership_queue = vi.hoisted(() => vi.fn())
vi.mock('@helpers/api.minmatar.org/tribes', async (original) => ({ ...(await original() as object), ...api }))
vi.mock('@helpers/fetching/characters', () => ({ get_characters_summary_sorted: async () => ({ characters: [] }) }))
vi.mock('@helpers/permissions', async (original) => ({ ...(await original() as object), get_user_profile: async () => null }))
vi.mock('@helpers/gates', async (original) => ({ ...(await original() as object), get_gates: async () => ({}), can: () => true }))
vi.mock('@helpers/fetching/membership_workspace', () => ({ load_membership_queue, load_membership_workspace: async () => { throw new Error('reload') } }))

import Admin from '@/pages/partials/tribe_admin_settings_component.astro'
import Discord from '@/pages/partials/tribe_discord_component.astro'
import Events from '@/pages/partials/tribe_group_events_component.astro'
import Follows from '@/pages/partials/tribe_group_corporation_follows_component.astro'
import Invitation from '@/pages/partials/tribe_group_invitation_component.astro'
import Review from '@/pages/partials/tribe_group_membership_review_component.astro'
import Seats from '@/pages/partials/tribe_group_chief_seats_component.astro'
import Settings from '@/pages/partials/tribe_group_settings_component.astro'
import Status from '@/pages/partials/tribe_group_status_component.astro'
import Structure from '@/pages/partials/tribe_structure_component.astro'
import Swap from '@/pages/partials/tribe_chief_swap_component.astro'
import Volunteer from '@/pages/partials/tribe_chief_volunteer_component.astro'
import Volunteers from '@/pages/partials/tribe_chief_volunteers_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'pilot' }).encode()
const AGAIN = { label: 'Try again', repeat: true }
const IDS = 'tribe_id=3&group_id=7'

async function call(partial: any, method: string, query = IDS, form: Record<string, string> = {}) {
    const response = await (await AstroContainer.create()).renderToResponse(partial, {
        request: new Request(`http://localhost:4321/partials/x/?${query}`, {
            method,
            body: method === 'POST' ? new URLSearchParams(form) : undefined,
            headers: { Cookie: `auth_token=${AUTH_TOKEN}`, 'HX-Request': 'true' },
        }),
    })
    return { html: await response.text(), headers: response.headers, toast: JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] }
}

beforeEach(() => {
    vi.resetAllMocks()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    // What a partial shows after the action isn't tested here: most load nothing and offer to try again.
    for (const name of ['get_tribe', 'get_tribe_group', 'get_group_events', 'get_chief_volunteers', 'get_memberships', 'get_my_invitations'])
        api[name].mockRejectedValue(new Error('not loaded'))
    api.get_group_corporation_follows.mockResolvedValue([])
    load_membership_queue.mockResolvedValue([{ membership_id: 9, character_name: 'Runa Sted' }])
})

type Case = [string, any, string, string, Record<string, string>, string, unknown, string, string]
const CHARACTERS = { character_ids: '[5]' }
const ACTIONS: Case[] = [
    ['apply', Status, 'POST', IDS, CHARACTERS, 'apply_to_group', {}, 'Application sent', "Your application wasn't sent"],
    ['add a character', Status, 'POST', `${IDS}&membership_id=9&character_id=5`, { character_ids: 'null' }, 'add_character_to_membership', {}, 'Character added', "The character wasn't added"],
    ['remove a character', Status, 'DELETE', `${IDS}&membership_id=9&character_id=5`, {}, 'delete_membership_character', undefined, 'Character removed', "The character wasn't removed"],
    ['withdraw', Status, 'DELETE', `${IDS}&membership_id=9&was=pending`, {}, 'leave_group', undefined, 'Application withdrawn', "Your application wasn't withdrawn"],
    ['leave', Status, 'DELETE', `${IDS}&membership_id=9&was=active`, {}, 'leave_group', undefined, 'You left the group', "You didn't leave the group"],
    ['join by invite', Invitation, 'POST', `${IDS}&invitation_id=2&action=accept`, CHARACTERS, 'accept_invitation', {}, "You're in the group", "You didn't join"],
    ['decline an invite', Invitation, 'POST', `${IDS}&invitation_id=2&action=decline`, {}, 'decline_invitation', {}, 'Invite declined', "The invite wasn't declined"],
    ['volunteer', Volunteer, 'POST', IDS, {}, 'volunteer_for_chief', {}, 'Sent to the executor', "You weren't added"],
    ['offer for a seat', Seats, 'POST', `${IDS}&action=volunteer`, {}, 'volunteer_for_chief', {}, 'Offer sent', "Your offer wasn't sent"],
    ['withdraw an offer', Seats, 'POST', `${IDS}&action=withdraw&offer_id=4`, {}, 'withdraw_chief_volunteer', {}, 'Offer withdrawn', "Your offer wasn't withdrawn"],
    ['appoint', Volunteers, 'POST', `${IDS}&action=appoint&volunteer_id=4`, {}, 'answer_chief_volunteer', { character_name: 'Runa Sted' }, 'Runa Sted is chief', "The chief wasn't changed"],
    ['decline a volunteer', Volunteers, 'POST', `${IDS}&action=decline&volunteer_id=4`, {}, 'answer_chief_volunteer', { character_name: 'Runa Sted' }, 'Runa Sted declined', "The pilot wasn't declined"],
    ['swap', Swap, 'POST', `${IDS}&user_id=8`, {}, 'set_chief', { character_name: 'Runa Sted' }, 'Runa Sted is chief', "The chief wasn't changed"],
    ['remove a chief', Swap, 'POST', `${IDS}&clear=1`, {}, 'set_chief', { character_name: '' }, 'Chief removed', "The chief wasn't changed"],
    ['step down', Swap, 'POST', `${IDS}&step_down=1`, {}, 'step_down_chief', {}, 'You stepped down', "You didn't step down"],
    ['cancel an event', Events, 'POST', `${IDS}&event_id=6`, {}, 'cancel_tribe_event', {}, 'Event cancelled', "The event wasn't cancelled"],
    ['approve a corporation', Follows, 'POST', IDS, { decision: 'approve', follow_id: '2' }, 'decide_group_corporation_follow', [{ follow_id: 2, corporation_name: 'Ember Forge', status: 'approved' }], 'Ember Forge approved', "That wasn't saved"],
    ['revoke a corporation', Follows, 'POST', IDS, { decision: 'revoke', follow_id: '2' }, 'decide_group_corporation_follow', [{ follow_id: 2, corporation_name: 'Ember Forge', status: 'revoked' }], 'Ember Forge revoked', "That wasn't saved"],
]

describe('done and failed', () => {
    it.each(ACTIONS)('%s', async (_, partial, method, query, form, request, answer, done, failed) => {
        api[request].mockResolvedValue(answer)
        expect((await call(partial, method, query, form)).toast).toEqual({ text: done })
        api[request].mockRejectedValue(new Error('fetch failed'))
        expect((await call(partial, method, query, form)).toast).toEqual({ text: failed, tone: 'failed', action: AGAIN })
    })

    it('a refused application says why, with no Try again', async () => {
        api.apply_to_group.mockRejectedValue(new Error('You left this group today', { cause: 403 }))
        expect((await call(Status, 'POST', IDS, CHARACTERS)).toast).toEqual({ text: "Your application wasn't sent. You left this group today", tone: 'failed' })
    })
})

it('a decision on a member names them on the page that opens; a failed one stays in the form', async () => {
    for (const [action, text] of [['approve', 'Runa Sted approved'], ['deny', 'Runa Sted declined'], ['inactive', 'Runa Sted marked inactive'], ['remove', 'Runa Sted removed']]) {
        api.approve_membership.mockResolvedValue({})
        const decided = await call(Review, 'POST', `${IDS}&membership_id=9&action=${action}`)
        expect(decided.toast).toEqual({ text })
        expect(decided.headers.get('HX-Refresh')).toBe('true')
    }
    api.deny_membership.mockRejectedValue(new Error('Give a reason'))
    const refused = await call(Review, 'POST', `${IDS}&membership_id=9&action=deny`)
    expect(refused.toast).toBeUndefined()
    expect(refused.html).toContain('Give a reason')
})

it('a changed tribe or group is named on the page that opens; a refused one says why in the dialog', async () => {
    api.update_tribe_group.mockResolvedValue({ name: 'Mining' })
    const archived = await call(Structure, 'POST', `action=archive&${IDS}`)
    expect(archived.toast).toEqual({ text: 'Mining archived' })
    expect(archived.headers.get('HX-Redirect')).toContain('/alliance/tribes/3')
    expect((await call(Structure, 'POST', `action=restore&${IDS}`)).toast).toEqual({ text: 'Mining restored' })
    expect((await call(Structure, 'POST', `action=rename&${IDS}`, { name: 'Mining' })).toast).toEqual({ text: 'Renamed to Mining' })
    api.create_tribe_group.mockResolvedValue({ id: 8 })
    expect((await call(Structure, 'POST', 'action=new_group&tribe_id=3', { name: 'Gas' })).toast).toEqual({ text: 'Gas created' })
    api.update_tribe_group.mockRejectedValue(new Error('no'))
    expect((await call(Structure, 'POST', `action=archive&${IDS}`)).toast).toBeUndefined()
})

describe('settings', () => {
    it('a saved section is named in a toast; what was not saved stays in its form', async () => {
        const seats = { chiefs: [], can_manage: true, can_set_chief: true, chief_target: 2, name: 'Mining' }
        api.get_tribe_group.mockResolvedValue(seats)
        api.set_chief_target.mockResolvedValue({})
        const saved = await call(Settings, 'POST', `section=chiefs&${IDS}`, { chief_target: '2' })
        expect(saved.toast).toEqual({ text: 'Chiefs saved' })
        expect(saved.html).not.toContain('Chiefs saved')
        api.set_chief_target.mockRejectedValue(new Error('Too many'))
        const refused = await call(Settings, 'POST', `section=chiefs&${IDS}`, { chief_target: '2' })
        expect(refused.toast).toBeUndefined()
        expect(refused.html).toContain('Not saved: Too many')
    })

    it("a tribe's own settings name the tribe", async () => {
        api.get_tribe.mockResolvedValue({ id: 3, name: 'Supply' })
        api.update_tribe_settings.mockResolvedValue({})
        expect((await call(Admin, 'POST', 'tribe_id=3')).toast).toEqual({ text: 'Supply saved' })
    })

    it("the tribe's Discord: saved and disconnected in a toast, a refusal in the form", async () => {
        api.get_tribe_discord.mockResolvedValue({ available: true, connected: false, checked: true, checked_at: null, roles: [], mappings: [], bot_access: { permissions: [], administrator: false } })
        expect((await call(Discord, 'POST', 'tribe_id=3', { action: 'save_roles' })).toast).toEqual({ text: 'Roles saved' })
        expect((await call(Discord, 'POST', 'tribe_id=3', { action: 'disconnect' })).toast).toEqual({ text: 'Discord bot disconnected' })
        expect((await call(Discord, 'GET', 'tribe_id=3&discord_bot=connected')).toast).toEqual({ text: 'Discord bot updated' })
        expect((await call(Discord, 'GET', 'tribe_id=3')).toast).toBeUndefined()
        api.save_tribe_discord_roles.mockRejectedValue(new Error('no'))
        const refused = await call(Discord, 'POST', 'tribe_id=3', { action: 'save_roles' })
        expect(refused.toast).toBeUndefined()
        expect(refused.html).toContain('Those roles couldn')
    })
})
