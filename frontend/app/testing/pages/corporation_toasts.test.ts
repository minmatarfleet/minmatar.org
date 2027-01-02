// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
// What the corporation pages say when something is done or fails (#4243): one toast, no pop-up, no line in the page.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import * as jose from 'jose'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => Object.fromEntries([
    'create_corporation_application', 'move_my_application', 'accept_corporation_applications', 'reject_corporation_applications',
    'transfer_corporation_application', 'change_applicant_dual_citizen', 'change_member_dual_citizen',
    'promote_corporation_member', 'set_corporation_member_status', 'get_corporation_members', 'get_corporation_member_insights',
    'refresh_corporation', 'get_corporation_refresh', 'update_corporation_reddit_post', 'disconnect_reddit_account', 'get_corporation_reddit_post',
    'update_corporation_page_text', 'get_corporation_page_text', 'update_corporation_forum_post', 'get_corporation_forum_post',
    'get_managed_corporation_requirements', 'delete_corporation_requirement', 'create_corporation_requirement',
    'get_corporation_fleet_follows', 'save_corporation_fleet_follow', 'remove_corporation_fleet_follow',
    'get_corporation_discord', 'update_corporation_discord', 'approve_corporation_discord_members', 'keep_corporation_discord_member',
    'post_departure_answers', 'get_departures', 'get_flagged_joins', 'keep_flagged_join', 'clear_rejoin_flag',
    'post_corporation_graduation_review', 'get_corporation_graduation', 'get_corporation_info',
].map((name) => [name, vi.fn()])))
const fetching = vi.hoisted(() => ({ get_application_by_id: vi.fn(), get_applications_data: vi.fn() }))
const mocked = vi.hoisted(() => (api: object) => async (original: () => Promise<unknown>) => {
    const real = await original() as object
    return { ...real, ...Object.fromEntries(Object.entries(api).filter(([name]) => name in real)) }
})
vi.mock('@helpers/api.minmatar.org/corporations', mocked(api))
vi.mock('@helpers/api.minmatar.org/applications', mocked(api))
vi.mock('@helpers/api.minmatar.org/dual_citizens', mocked(api))
vi.mock('@helpers/api.minmatar.org/exits', mocked(api))
vi.mock('@helpers/api.minmatar.org/recruitment', mocked(api))
vi.mock('@helpers/api.minmatar.org/reddit', mocked(api))
vi.mock('@helpers/fetching/applications', mocked({ ...fetching, get_application_recruiter_context: async () => ({ history: null, show_activity: false, dual_citizen: null }) }))
vi.mock('@helpers/pages/applications', mocked(fetching))
vi.mock('@helpers/corporations/corporation_application', mocked({ descriptionFromCorporationFormData: () => 'answers' }))
vi.mock('@helpers/fetching/doctrine_readiness', mocked({ applicant_doctrine_readiness: async () => null }))
vi.mock('@helpers/gates', async (original) => ({ ...(await original() as object), get_gates: async () => ({}), can: () => true, can_open_applications: () => true }))

import Application from '@/pages/partials/corporation_application_component.astro'
import ApplicationItem from '@/pages/partials/corporation_application_item_component.astro'
import Departures from '@/pages/partials/corporation_departures_component.astro'
import Discord from '@/pages/partials/corporation_discord_component.astro'
import Follows from '@/pages/partials/corporation_fleet_follows_component.astro'
import Forum from '@/pages/partials/corporation_forum_post_component.astro'
import Graduation from '@/pages/partials/corporation_graduation_component.astro'
import Member from '@/pages/partials/corporation_member_insights_component.astro'
import Move from '@/pages/partials/corporation_application_move_component.astro'
import PageText from '@/pages/partials/corporation_page_text_component.astro'
import Reddit from '@/pages/partials/corporation_settings_component.astro'
import Refresh from '@/pages/partials/corporation_refresh_component.astro'
import Requirements from '@/pages/partials/corporation_requirements_settings_component.astro'
import Send from '@/pages/partials/corporation_application_send_component.astro'
import { corporation_discord_settings } from '../../rust/fixtures/features/corporation-discord'
import { member_insights, roster_member } from '../../rust/fixtures/features/corporation-members'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'ceo' }).encode()
const AGAIN = { label: 'Try again', repeat: true }
const CORPORATION = JSON.stringify({ id: 98000001, name: 'Ember Forge' })
const OTHER = JSON.stringify({ id: 98000002, name: 'Cinder Vanguard' })
const ID = 'corporation_id=98000001'
const APPLICATION = `corporation=${encodeURIComponent(CORPORATION)}&application_id=9`

async function call(partial: any, query: string, form?: Record<string, string>) {
    const response = await (await AstroContainer.create()).renderToResponse(partial, {
        request: new Request(`http://localhost:4321/partials/x/?${query}`, {
            method: form ? 'POST' : 'GET',
            body: form && new URLSearchParams(form),
            headers: { Cookie: `auth_token=${AUTH_TOKEN}`, 'HX-Request': 'true' },
        }),
    })
    const triggers = JSON.parse(response.headers.get('HX-Trigger') ?? '{}')
    return { html: await response.text(), headers: response.headers, triggers, toast: triggers['toast:show'] }
}

beforeEach(() => {
    vi.resetAllMocks()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    api.get_corporation_info.mockResolvedValue({ corporation_id: 98000001, corporation_name: 'Ember Forge' })
    api.get_corporation_discord.mockResolvedValue(corporation_discord_settings())
    api.get_departures.mockResolvedValue([])
    api.get_flagged_joins.mockResolvedValue([])
    fetching.get_applications_data.mockResolvedValue({
        corporations_applications: [{ corporation_id: 98000001, applications: [{ id: 9, character_id: 5, character_name: 'Runa Sted' }] }],
    })
    // The page after the action isn't tested here: it only names the pilot.
    fetching.get_application_by_id.mockResolvedValue({ id: 9, character_id: 5, character_name: 'Runa Sted', status: 'pending', description: '', alts: [] })
    const row = roster_member({ character_id: 5, character_name: 'Runa Sted' })
    api.get_corporation_members.mockResolvedValue([row])
    api.get_corporation_member_insights.mockResolvedValue(member_insights())
})

const REJECTION = { data: JSON.stringify({ reason: 'other', note: 'Not now' }) }
const DECISIONS: [string, any, string, Record<string, string>, string, string, string][] = [
    ['accept', Application, `${APPLICATION}&action=accept`, {}, 'accept_corporation_applications', 'Runa Sted accepted', "Runa Sted wasn't accepted"],
    ['decline', Application, `${APPLICATION}&action=deny`, REJECTION, 'reject_corporation_applications', 'Runa Sted declined', "Runa Sted wasn't declined"],
    ['transfer', Application, `${APPLICATION}&action=transfer&target_corporation=${encodeURIComponent(OTHER)}`, {}, 'transfer_corporation_application', 'Runa Sted moved to Cinder Vanguard', "Runa Sted wasn't moved"],
    ['flag an applicant', Application, `${APPLICATION}&action=flag_dual_citizen`, { reason: 'x' }, 'change_applicant_dual_citizen', 'Runa Sted flagged as a dual citizen', "Runa Sted wasn't changed"],
    ['unflag an applicant', Application, `${APPLICATION}&action=remove_dual_citizen`, {}, 'change_applicant_dual_citizen', "Runa Sted isn't a dual citizen", "Runa Sted wasn't changed"],
    ['accept in the list', ApplicationItem, `${APPLICATION}&action=accept`, {}, 'accept_corporation_applications', 'Runa Sted accepted', "Runa Sted wasn't accepted"],
    ['decline in the list', ApplicationItem, `${APPLICATION}&action=deny`, REJECTION, 'reject_corporation_applications', 'Runa Sted declined', "Runa Sted wasn't declined"],
    ['promote', Member, `${ID}&character_id=5&action=promote`, {}, 'promote_corporation_member', 'Runa Sted is an active member', "Runa Sted wasn't changed"],
    ['put on leave', Member, `${ID}&character_id=5&action=leave`, {}, 'set_corporation_member_status', 'Runa Sted is on leave', "Runa Sted wasn't changed"],
    ['take off leave', Member, `${ID}&character_id=5&action=restore`, {}, 'set_corporation_member_status', 'Runa Sted is back from leave', "Runa Sted wasn't changed"],
    ['make alumni', Member, `${ID}&character_id=5&action=alumni`, { reason: 'x' }, 'set_corporation_member_status', 'Runa Sted made alumni', "Runa Sted wasn't changed"],
    ['flag a member', Member, `${ID}&character_id=5&action=flag_dual_citizen`, { reason: 'x' }, 'change_member_dual_citizen', 'Runa Sted flagged as a dual citizen', "Runa Sted wasn't changed"],
]

describe('a pilot, done and failed', () => {
    it.each(DECISIONS)('%s', async (_, partial, query, form, request, done, failed) => {
        api[request].mockResolvedValue({})
        const answer = await call(partial, query, form)
        expect(answer.toast).toEqual({ text: done })
        // The list reloads only when something changed.
        expect('corporation-members-changed' in answer.triggers).toBe(partial === Member)

        api[request].mockRejectedValue(new Error('fetch failed'))
        const broken = await call(partial, query, form)
        expect(broken.toast).toEqual({ text: failed, tone: 'failed', action: AGAIN })
        expect(broken.html).not.toContain('show_alert_dialog({"')
        expect(broken.triggers).not.toHaveProperty('corporation-members-changed')

        api[request].mockRejectedValue(new Error('They already left', { cause: 409 }))
        expect((await call(partial, query, form)).toast).toEqual({ text: `${failed}. They already left`, tone: 'failed' })
    })
})

it('sending or moving an application says so on the page that opens, and a refusal stays above Send', async () => {
    api.create_corporation_application.mockResolvedValue({})
    const sent = await call(Send, ID, { answer: 'x' })
    expect(sent.toast).toEqual({ text: 'Application sent' })
    expect(sent.headers.get('HX-Redirect')).toContain('/alliance/corporations/')
    api.move_my_application.mockResolvedValue({})
    expect((await call(Move, ID, {})).toast).toEqual({ text: 'Application moved' })

    api.move_my_application.mockRejectedValue(new Error('Too late'))
    const refused = await call(Move, ID, {})
    expect(refused.toast).toBeUndefined()
    expect(refused.html).toContain('Too late')
})

it('a refresh that did not start offers Try again', async () => {
    api.get_corporation_refresh.mockResolvedValue({ esi_refreshed_at: null })
    api.refresh_corporation.mockRejectedValue(new Error('fetch failed'))
    const { toast, html } = await call(Refresh, ID, {})
    expect(toast).toEqual({ text: "The refresh didn't start", tone: 'failed', action: AGAIN })
    expect(html).not.toMatch(/<button[^>]*disabled/)
})

const REDDIT = { title: 'Fly with us', content: 'Text', delivery_method: 'discord_reminder', paused: false, reddit_account: null, subreddit: 'evejobs', upcoming: [], markdown_problems: [], automatic_status: '' }
it('the recruiting post saves while someone types: one toast that replaces the last', async () => {
    api.get_corporation_reddit_post.mockResolvedValue(REDDIT)
    const saved = await call(Reddit, `${ID}&corporation=ember-forge`, { title: 'Fly with us' })
    expect(saved.toast).toEqual({ text: 'Settings saved', key: 'corporation-settings' })
    expect(saved.html).not.toContain('Settings saved')
    expect((await call(Reddit, `${ID}&corporation=ember-forge&reddit=connected`)).toast).toMatchObject({ text: 'Reddit account linked' })

    api.update_corporation_reddit_post.mockRejectedValue(new Error('fetch failed'))
    const failed = await call(Reddit, `${ID}&corporation=ember-forge`, { title: 'Fly with us' })
    expect(failed.toast).toBeUndefined()
    expect(failed.html).toContain('Saving failed. Try again.')
})

it('the page text offers the page; a refused one stays in the form', async () => {
    api.get_corporation_page_text.mockResolvedValue({ tagline: '', new_pilots_line: '', introduction: '', biography: '', highlights: '', activity_summary: '' })
    expect((await call(PageText, ID, { tagline: 'x' })).toast).toEqual({ text: 'Page text saved', link: { label: 'See the page', href: '/alliance/corporations/98000001/' } })
    api.update_corporation_page_text.mockRejectedValue(new Error('fetch failed'))
    const failed = await call(PageText, ID, { tagline: 'typed' })
    expect(failed.toast).toBeUndefined()
    expect(failed.html).toContain('role="alert"')
    expect(failed.html).toContain('typed')
})

it('the forum thread is linked or removed', async () => {
    api.get_corporation_forum_post.mockResolvedValue({ exists: false })
    expect((await call(Forum, ID, { action: 'save', url: 'https://forums.eveonline.com/t/1' })).toast).toEqual({ text: 'Thread linked' })
    expect((await call(Forum, ID, { action: 'remove' })).toast).toEqual({ text: 'Thread link removed' })
})

it('requirements say they are saved; a refused one stays above the list', async () => {
    api.get_managed_corporation_requirements.mockResolvedValue({ rules: [], max_rules: 10, kinds: [], interview_topics: [], max_topics: 5 })
    expect((await call(Requirements, ID, { action: 'remove', rule_id: '3' })).toast).toEqual({ text: 'Requirements saved' })
    api.delete_corporation_requirement.mockRejectedValue(new Error('fetch failed'))
    const failed = await call(Requirements, ID, { action: 'remove', rule_id: '3' })
    expect(failed.toast).toBeUndefined()
    expect(failed.html).toContain('role="alert"')
})

it('following fleet pings says who has to approve, and what stopped', async () => {
    const data = (status: string) => ({ bot_ready: true, channels: [], followable_groups: [], follows: [{ tribe_group_id: 4, group_name: 'Mining', tribe_name: 'Industry', channel_id: '1', channel_name: 'pings', status, warnings: [] }] })
    const form = { action: 'save', tribe_group_id: '4', channel_id: '1' }
    api.save_corporation_fleet_follow.mockResolvedValue(data('requested'))
    expect((await call(Follows, ID, form)).toast).toEqual({ text: "Sent to the group's chief to approve" })
    api.save_corporation_fleet_follow.mockResolvedValue(data('approved'))
    expect((await call(Follows, ID, form)).toast).toEqual({ text: 'Channel changed for Mining' })
    api.remove_corporation_fleet_follow.mockResolvedValue({ ...data('approved'), follows: [] })
    expect((await call(Follows, ID, { ...form, action: 'remove', group_name: 'Mining' })).toast).toEqual({ text: 'Stopped following Mining' })
})

describe('the Discord server', () => {
    it.each([
        ['save', { action: 'save', invite_url: 'https://discord.gg/x' }, 'Discord server saved'],
        ['save access', { action: 'save_access' }, 'Access saved. Roles update in a few minutes'],
        ['approve removals', { action: 'approve_members' }, "Approved. They're removed within the hour"],
    ])('%s', async (_, form, text) => {
        const { toast, html } = await call(Discord, ID, form as Record<string, string>)
        expect(toast).toEqual({ text })
        expect(html).not.toContain('corp-discord__flash')
    })

    it('a refused save stays in the section', async () => {
        api.update_corporation_discord.mockRejectedValue(new Error('fetch failed'))
        const { toast, html } = await call(Discord, ID, { action: 'save', invite_url: 'https://discord.gg/x' })
        expect(toast).toBeUndefined()
        expect(html).toContain('Saving failed. Try again.')
    })

    it('a connected bot is said once, not on each check', async () => {
        expect((await call(Discord, `${ID}&discord_bot=connected`)).toast).toEqual({ text: 'Discord bot updated' })
        expect((await call(Discord, `${ID}&discord_bot=connected&poll=2`)).toast).toBeUndefined()
    })
})

it('a departure is saved, and an unfinished one says what to fix', async () => {
    expect((await call(Departures, ID, { reason: 'left', rows: '4' })).toast).toEqual({ text: 'Departure saved' })
    expect((await call(Departures, ID, { action: 'keep', join_id: '2', note: 'x' })).toast).toEqual({ text: 'Kept, with your note' })
    const unfinished = await call(Departures, ID, { reason: 'left' })
    expect(unfinished.toast).toBeUndefined()
    expect(unfinished.html).toContain('Tick at least one pilot first.')
})

it('an Academy review names the pilot; a failed one stays in the review', async () => {
    api.get_corporation_graduation.mockResolvedValue({ pilots: [], corporations: [], graduates: [], bar: { review_after_days: 180 } })
    api.post_corporation_graduation_review.mockResolvedValue(201)
    expect((await call(Graduation, ID, { character_id: '5', character_name: 'Runa Sted', decision: 'release' })).toast).toEqual({ text: 'Runa Sted released from the Academy' })
    api.post_corporation_graduation_review.mockRejectedValue(new Error('fetch failed'))
    expect((await call(Graduation, ID, { character_id: '5', character_name: 'Runa Sted', decision: 'release' })).toast).toBeUndefined()
})
