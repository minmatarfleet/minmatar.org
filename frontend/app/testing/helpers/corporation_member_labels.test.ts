import { describe, expect, it } from 'vitest'
import { MEMBER_ATTENTION_GROUPS, MEMBER_FOCUSES, group_corporation_members, member_sorts } from '@helpers/corporations/detail'
import { member_labels, week_bars } from '@helpers/corporations/member_labels'
import { i18n } from '@helpers/i18n'
import { roster_member } from '../../rust/fixtures/features/corporation-members'

const NOW = new Date('2026-12-27T12:00:00Z')
const labels = member_labels(i18n(new URL('http://localhost/')).t, NOW)

const row = (overrides: Partial<Parameters<typeof roster_member>[0]> = {}, alts: Parameters<typeof roster_member>[0][] = []) => {
    const main = { user_name: 'ada', primary_character_id: 1, primary_character_name: 'Ada' }
    return group_corporation_members([
        roster_member({ character_id: 1, character_name: 'Ada', ...main, ...overrides }),
        ...alts.map((alt) => roster_member({ ...main, ...alt })),
    ])[0]
}
const figure = (overrides: Parameters<typeof row>[0], metric: Parameters<typeof labels.figure>[1]) => labels.figure(row(overrides), metric)

describe('Members tab words (#4066)', () => {
    it('every sort has a name, a heading and two different orders', () => {
        for (const sort of new Set(MEMBER_FOCUSES.flatMap(member_sorts))) {
            expect(labels.sort(sort), sort).toMatch(/\w/)
            expect(labels.column(sort), sort).toMatch(/\w/)
            const { desc, asc } = labels.directions(sort)
            expect(desc, sort).not.toBe(asc)
        }
        expect(labels.directions('last')).toEqual({ desc: 'Newest first', asc: 'Oldest first' })
        expect(labels.directions('name')).toEqual({ desc: 'Z to A', asc: 'A to Z' })
    })

    it('every problem has a heading', () => {
        const headings = MEMBER_ATTENTION_GROUPS.map(labels.attention_group)
        expect(new Set(headings).size).toBe(MEMBER_ATTENTION_GROUPS.length)
    })

    it('says how long ago, and goes quiet after two weeks and after 90 days', () => {
        expect(figure({ last_fleet_at: '2026-12-27T01:00:00Z' }, 'last')).toEqual({ text: 'Today', tone: undefined })
        expect(figure({ last_fleet_at: '2026-12-26T01:00:00Z' }, 'last').text).toBe('Yesterday')
        expect(figure({ last_fleet_at: '2026-12-07T12:00:00Z' }, 'last')).toEqual({ text: '20 days ago', tone: 'stale' })
        expect(figure({ last_fleet_at: '2026-01-01T00:00:00Z' }, 'last').text).toBe('Not in 90 days')
        expect(figure({ last_active_at: null }, 'last_active').text).toBe('Not in 90 days')
    })

    it('writes the figure of every sort', () => {
        const pilot = { corp_joined_at: '2024-08-21T00:00:00Z', community_status: 'trial', voice_hours_90d: 10.6, mining_fleets_90d: 3 }
        expect(figure(pilot, 'joined').text).toBe('2 yr 4 mo 6 d')
        expect(figure(pilot, 'status').text).toBe('Trial')
        expect(figure(pilot, 'timezone').text).toBe('EUTZ')
        expect(figure(pilot, 'voice').text).toBe('11 h')
        expect(figure(pilot, 'name').text).toBe('Ada')
        expect(figure(pilot, 'mining_fleets').text).toBe('3')
    })

    it('tells zero from not known', () => {
        expect(figure({}, 'mined').text).toBe('—')
        expect(figure({}, 'buyback').text).toBe('—')
        expect(figure({}, 'last_mined').text).toBe('—')
        expect(figure({}, 'mining_fleets').text).toBe('—')
        expect(figure({ corp_joined_at: null }, 'joined').text).toBe('—')
        expect(figure({ buyback_isk_90d: 0, buyback_contracts_90d: 0 }, 'buyback')).toEqual({ text: '0', sub: undefined })
        expect(figure({ buyback_isk_90d: 5_000_000, buyback_contracts_90d: 1 }, 'buyback').sub).toBe('1 contract')
        expect(figure({ mining_scope: false }, 'last_mined')).toEqual({ text: 'No mining access', tone: 'warn' })
    })

    it('notes only what is notable, a problem before a status', () => {
        expect(labels.note(row())).toBeNull()
        expect(labels.note(row({ community_status: 'trial' }))?.text).toBe('On trial')
        expect(labels.note(row({ community_status: 'trial', trial_ready: true }))).toEqual({ text: 'Trial bar met', tone: 'good' })
        expect(labels.note(row({ community_status: 'on_leave' }))).toEqual({ text: labels.status('on_leave'), tone: 'muted' })
        expect(labels.note(row({ user_name: null, primary_character_id: null, primary_character_name: null, registered: false }))?.text).toBe('No site account')
        expect(labels.note(row({ registered: false, token_count: 0, token_level: '' }))?.text).toBe('No EVE login')
    })

    it('names the characters a problem is about', () => {
        const readd = row({ needs_readd: true, esi_suspended: true }, [{ character_id: 2, character_name: 'Bo', needs_readd: true, esi_suspended: true }])
        expect(labels.problem(readd, 'esi')).toBe('Main, Bo')
        const disliked = row({}, [{ character_id: 2, character_name: 'Bo', minmatar_standing: -2.5 }])
        expect(labels.problem(disliked, 'standing')).toMatch(/^Bo, .2\.5/)
        expect(labels.problem(row({ fleets_90d: 7, kills_90d: 1200 }), 'ready')).toBe('7 fleets, 1,200 kills')
        expect(labels.problem(row({ mining_scope: false }), 'no_mining')).toBe('Mining ledger not shared')
    })

    it('scales the weekly bars to the best week and keeps a small week visible', () => {
        expect(week_bars([0, 1, 50, 100])).toEqual([0, 12, 50, 100])
        expect(week_bars([0, 0])).toEqual([])
    })
})
