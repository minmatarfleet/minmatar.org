// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
// The Members tab's list and an opened pilot (#4066).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const api = vi.hoisted(() => ({ members: vi.fn(), access: vi.fn(), insights: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/corporations', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/corporations')>()),
    get_corporation_members: api.members,
    get_corporation_member_access: api.access,
    get_corporation_member_insights: api.insights,
}))

import MembersTable from '@/pages/partials/corporation_members_table_component.astro'
import MemberInsights from '@/pages/partials/corporation_member_insights_component.astro'
import { member_insights, roster_member } from '../../rust/fixtures/features/corporation-members'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'ceo' }).encode()
const headers = { cookie: `auth_token=${AUTH_TOKEN}` }
const days_ago = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString()

async function list(query = '') {
    const container = await AstroContainer.create()
    const url = `http://localhost:4321/partials/corporation_members_table_component/?corporation_id=98000001${query}`
    return text(await container.renderToString(MembersTable, { request: new Request(url, { headers }) }))
}

async function opened(character_id: number, query = '') {
    const container = await AstroContainer.create()
    const url = `http://localhost:4321/partials/corporation_member_insights_component/?corporation_id=98000001&character_id=${character_id}${query}`
    return text(await container.renderToString(MemberInsights, { request: new Request(url, { headers }) }))
}

const text = (html: string) => html.replace(/\s+/g, ' ')
const names = (html: string) => [...html.matchAll(/member__title"[^>]*>([^<]+)</g)].map((match) => match[1].trim())
const headings = (html: string) => [...(html.match(/<thead.*?<\/thead>/)?.[0] ?? '').matchAll(/member-table__sort[^>]*>([^<]+)</g)].map((match) => match[1].trim())
/** What a pilot's row says, without its opened part. */
const row_of = (html: string, name: string) =>
    (html.split('<tbody').find((part) => part.includes(`>${name}</span>`)) ?? '').split('member__detail')[0].replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ')

beforeEach(() => {
    api.members.mockReset()
    api.access.mockReset().mockResolvedValue({ can_promote_trials: true, can_put_on_leave: true, can_restore_members: true })
    api.insights.mockReset().mockResolvedValue(member_insights())
})

describe('the list', () => {
    beforeEach(() => api.members.mockResolvedValue([
        roster_member({ character_id: 1, character_name: 'Ada', fleets_90d: 5, kills_90d: 9, voice_hours_90d: 50, last_fleet_at: days_ago(2) }),
        roster_member({ character_id: 2, character_name: 'Bo', fleets_90d: 8, kills_90d: 3, voice_hours_90d: 2, last_fleet_at: days_ago(40), community_status: 'on_leave' }),
    ]))

    test('shows fleets, kills and the last fleet, most fleets first', async () => {
        const html = await list()
        expect(headings(html)).toEqual(['Pilot', 'Fleets, 90 days', 'Kills', 'Last fleet'])
        expect(names(html)).toEqual(['Bo', 'Ada'])
        expect(row_of(html, 'Ada')).toMatch(/5 .*9 .*2 days ago/)
    })

    test('the third column follows the sort', async () => {
        const html = await list('&sort=voice')
        expect(headings(html)).toEqual(['Pilot', 'Fleets, 90 days', 'Voice', 'Last fleet'])
        expect(names(html)).toEqual(['Ada', 'Bo'])
        expect(row_of(html, 'Ada')).toContain('50 h')
    })

    test('a line under the name only says what is notable', async () => {
        const html = await list()
        expect(row_of(html, 'Bo')).toContain('On leave')
        expect(row_of(html, 'Ada')).not.toContain('Active')
    })

    test('offers only the status buttons the viewer may use', async () => {
        api.access.mockResolvedValue({ can_promote_trials: true, can_put_on_leave: false, can_restore_members: false })
        const html = await list()
        expect(html).toContain('Promote')
        expect(html).not.toContain('Put on leave')
        expect(html).not.toContain('Take off leave')
    })

    test('a search nobody matches says so and offers to clear it', async () => {
        const html = await list('&q=zzz')
        expect(names(html)).toEqual([])
        expect(html).toContain('zzz')
        expect(html).toContain('clear_search()')
    })

    test('shows 25 pilots a page', async () => {
        api.members.mockResolvedValue(Array.from({ length: 26 }, (_, i) => roster_member({ character_id: i + 1, character_name: `Pilot ${i + 1}`, fleets_90d: 26 - i })))
        expect(names(await list())).toHaveLength(25)
        const second = await list('&page=2')
        expect(names(second)).toEqual(['Pilot 26'])
        expect(second).toContain('26–26 / 26')
    })
})

describe('a mining corporation', () => {
    test('shows m³ mined, buyback with contracts and the last mining day', async () => {
        api.members.mockResolvedValue([roster_member({
            character_id: 1, character_name: 'Ada', mined_m3_90d: 3_600_000, weekly_mined_m3: [1, 2], last_mined_at: days_ago(3),
            buyback_isk_90d: 2_700_000_000, buyback_contracts_90d: 9, mining_days_90d: 5, mining_fleets_90d: 1,
        })])
        const html = await list('&focus=mining')
        expect(headings(html)).toEqual(['Pilot', 'Mined, 90 days', 'Buyback', 'Last mined'])
        expect(row_of(html, 'Ada')).toMatch(/3\.6M m³.*2\.7B.*9 contracts.*3 days ago/)
    })

    test('figures the viewer has no answer for are a dash, not zero', async () => {
        api.members.mockResolvedValue([roster_member({ character_id: 1, character_name: 'Ada' })])
        expect(row_of(await list('&focus=mining'), 'Ada')).toContain('—')
    })
})

describe('Needs attention', () => {
    const ready = Array.from({ length: 6 }, (_, i) => roster_member({ character_id: i + 1, character_name: `Trial ${i + 1}`, community_status: 'trial', trial_ready: true, can_promote: true }))

    test('groups pilots by problem and hides empty groups', async () => {
        api.members.mockResolvedValue([...ready, roster_member({ character_id: 50, character_name: 'Foe', minmatar_standing: -2 }), roster_member({ character_id: 51, character_name: 'Fine' })])
        const html = await list('&view=attention')
        const groups = [...html.matchAll(/<h3[^>]*>([^<]+)<span[^>]*>(\d+)</g)].map(([, label, count]) => [label.trim(), count])
        expect(groups).toEqual([['Trial bar met', '6'], ['Negative standing', '1']])
        expect(names(html)).not.toContain('Fine')
    })

    test('shows five of a problem, then Show all', async () => {
        api.members.mockResolvedValue(ready)
        const html = await list('&view=attention')
        expect(html.match(/x-show="all"/g)).toHaveLength(1)
        expect(html).toMatch(/Show all.*6/)
    })

    test('Promote is on a row only for who may promote, and hides while anyone is ticked', async () => {
        api.members.mockResolvedValue(ready.slice(0, 1))
        expect(await list('&view=attention')).toMatch(/x-show="picked\.length === 0"[^>]*ask\('promote', \[1\]\)/)
        api.access.mockResolvedValue({ can_promote_trials: false, can_put_on_leave: false, can_restore_members: false })
        expect(await list('&view=attention')).not.toContain("ask('promote', [1])")
    })

    // A pilot whose main is in another corporation is that one's to promote.
    test('a pilot the API says cannot be promoted has no Promote button and is not counted by the bar', async () => {
        api.members.mockResolvedValue([{ ...ready[0], can_promote: false }])
        const html = await list('&view=attention')
        expect(html).toContain('Trial 1')
        expect(html).not.toContain("ask('promote', [1])")
        expect(html).toMatch(/("|&quot;)promote("|&quot;):false/)
        expect(html).toContain("action !== 'promote' || this.people[id]?.promote")
    })

    test('says so when nothing is wrong', async () => {
        api.members.mockResolvedValue([roster_member({ character_id: 1, character_name: 'Fine' })])
        expect(await list('&view=attention')).toContain('Nobody needs attention.')
    })
})

describe('an opened pilot', () => {
    test('compares with active pilots over 90 days, with ships, kills and actions', async () => {
        api.members.mockResolvedValue([roster_member({ character_id: 1, character_name: 'Ada', fleets_90d: 48, kills_90d: 601, voice_hours_90d: 101 })])
        const html = await opened(1)
        expect(html).toMatch(/Well above.*48.*Below average.*601.*Above average.*101 h/)
        expect(html).toContain('42 of 44 on doctrine')
        expect(html).toMatch(/Harbinger.*Off doctrine/)
        expect(html).toContain('Put on leave')
        expect(html).toContain('Make alumni')
        expect(html).not.toContain('member-detail__trial"')
    })

    test('alts the viewer may not see are only counted', async () => {
        api.members.mockResolvedValue([roster_member({ character_id: 1, character_name: 'Ada', characters_hidden: true, hidden_character_count: 3 })])
        expect(await opened(1)).toMatch(/3 alts/)
    })

    test('a viewer without status actions gets none', async () => {
        api.members.mockResolvedValue([roster_member({ character_id: 1, character_name: 'Ada' })])
        api.insights.mockResolvedValue(member_insights({ status_actions: [] }))
        const html = await opened(1)
        expect(html).not.toContain('Put on leave')
        expect(html).not.toContain('Make alumni')
    })

    test('a pilot no longer on the roster offers a retry', async () => {
        api.members.mockResolvedValue([])
        const html = await opened(1)
        expect(html).not.toContain('class="member-detail"')
        expect(html).toContain('corporation_member_insights_component')
    })

    test('the same pilot under two problems opens each with its own id', async () => {
        api.members.mockResolvedValue([roster_member({ character_id: 1, character_name: 'Ada' })])
        expect(await opened(1, '&group=standing')).toContain('id="member-detail-standing-1"')
        expect(await opened(1)).toContain('id="member-detail-1"')
    })
})
