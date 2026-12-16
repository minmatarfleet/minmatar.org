import { describe, expect, it } from 'vitest'

import type { CampaignBattle, CampaignBattleDay } from '@dtypes/api.minmatar.org'
import {
    battle_filters_from,
    battle_sections,
    battle_summary,
    battle_tags,
    battle_view,
    br_links,
    day_heading,
    eve_day,
    eve_time,
    has_filters,
    is_major,
    isk_bar,
    near_text,
    our_share,
    pilot_odds,
    toggle_alliance,
} from '@helpers/campaign_battles'
import { battle_filter_params } from '@helpers/api.minmatar.org/campaigns'

const t = (key: string) => key

function battle(overrides: Partial<CampaignBattle> = {}): CampaignBattle {
    return {
        id: 1,
        source: 'feed',
        report_status: '',
        report_url: '',
        brtools_url: '',
        brtools_links: [],
        started_at: '2026-12-13T18:37:00Z',
        solar_system_name: 'G-5EN2',
        other_system_names: [],
        isk_ours: 7_000_000_000,
        isk_destroyed: 9_000_000_000,
        size: 'medium',
        our_pilot_count: 58,
        their_pilot_count: 155,
        third_party: false,
        mixed_sides: false,
        npsi: false,
        near_battle: null,
        undisclosed_phase: false,
        sides_known: true,
        systems: [],
        ...overrides,
    } as CampaignBattle
}

function day(overrides: Partial<CampaignBattleDay>): CampaignBattleDay {
    return { day: '2026-12-13', isk_ours: 0, isk_third_party: 0, battles: 0, third_party_battles: 0, ...overrides } as CampaignBattleDay
}

describe('battle filters in the URL', () => {
    it('reads what it knows and drops the rest', () => {
        const params = new URLSearchParams('view=compact&show=all&size=huge&with_alliance=1&with_alliance=x&system=30003730&day=2026-12-13&npsi=true&sort=isk&evil=1')
        expect(battle_view(params)).toBe('compact')
        expect(battle_filters_from(params)).toEqual({
            show: 'all', size: 'huge', with_alliance: [1], system: 30003730, day: '2026-12-13',
            npsi: true, report: false, multi_system: false, sort: 'isk',
        })
    })

    it('falls back to the defaults', () => {
        const params = new URLSearchParams('view=gallery&show=nobody&size=enormous&day=yesterday')
        expect(battle_view(params)).toBe('default')
        const filters = battle_filters_from(params)
        expect(filters).toMatchObject({ show: 'ours', size: 'all', day: null })
        expect(has_filters(filters)).toBe(false)
    })

    it('writes only what differs from the API defaults', () => {
        expect(battle_filter_params({ show: 'ours', size: 'all', sort: 'newest' }).toString()).toBe('')
        expect(battle_filter_params({ show: 'third_party', with_alliance: [1, 2], report: true }).toString())
            .toBe('show=third_party&with_alliance=1&with_alliance=2&report=true')
    })

    it('toggles an alliance', () => {
        expect(toggle_alliance({ with_alliance: [1] }, 2).with_alliance).toEqual([1, 2])
        expect(toggle_alliance({ with_alliance: [1, 2] }, 1).with_alliance).toEqual([2])
    })
})

describe('EVE time', () => {
    it('formats days and times in UTC', () => {
        expect(eve_day('2026-12-13T23:59:00Z')).toBe('2026-12-13')
        expect(eve_time('2026-12-13T18:37:12Z')).toBe('18:37')
        expect(eve_time(null)).toBe('–')
        expect(day_heading('en', '2026-12-13')).toBe('Sun 13 Dec')
    })
})

describe('battle_sections', () => {
    const days = [
        day({ day: '2026-12-15', third_party_battles: 1, isk_third_party: 550_000_000 }),
        day({ day: '2026-12-13', battles: 2, isk_ours: 30_000_000_000, third_party_battles: 7 }),
        day({ day: '2026-12-11', third_party_battles: 4 }),
        day({ day: '2026-12-10', battles: 1, isk_ours: 940_000_000 }),
    ]
    const sun_a = battle({ id: 1, started_at: '2026-12-13T18:37:00Z' })
    const sun_b = battle({ id: 2, started_at: '2026-12-13T09:35:00Z' })
    const thu = battle({ id: 3, started_at: '2026-12-10T22:32:00Z' })
    const early = battle({ id: 4, started_at: '2026-11-07T18:01:00Z', undisclosed_phase: true, isk_ours: 71_700_000_000 })

    it('groups by day with the third-party-only days between and the undisclosed phase last', () => {
        const sections = battle_sections([sun_a, sun_b, thu, early], days)
        expect(sections.map((section) => [section.key, section.battles.map((b) => b.id)])).toEqual([
            ['2026-12-15', []],
            ['2026-12-13', [1, 2]],
            ['2026-12-11', []],
            ['2026-12-10', [3]],
            ['undisclosed', [4]],
        ])
        expect(sections[1].summary).toEqual({ battles: 2, isk_ours: 30_000_000_000, third_party_battles: 7, isk_third_party: 0 })
        expect(sections[4].summary.isk_ours).toBe(71_700_000_000)
    })

    it('gives a day split across pages one heading', () => {
        const page_one = battle_sections([sun_a], days, { last: false })
        expect(page_one.map((section) => section.key)).toEqual(['2026-12-15', '2026-12-13'])
        const page_two = battle_sections([sun_b, thu], days, { previous: '2026-12-13', first: false })
        expect(page_two.map((section) => [section.key, section.heading])).toEqual([
            ['2026-12-13', false],
            ['2026-12-11', true],
            ['2026-12-10', true],
        ])
    })

    it('takes the undisclosed phase totals from the stats when a page holds only part of it', () => {
        const sections = battle_sections([early], days, { previous: '2026-12-10', first: false, undisclosed: { battles: 30, isk_ours: 90_000_000_000 } })
        expect(sections.at(-1)).toMatchObject({ key: 'undisclosed', summary: { battles: 30, isk_ours: 90_000_000_000 } })
    })

    it('lists only third-party days when we fought nowhere', () => {
        expect(battle_sections([], days).map((section) => section.key)).toEqual(['2026-12-15', '2026-12-11'])
    })
})

describe('sides and odds', () => {
    it('says who was outnumbered', () => {
        expect(pilot_odds(battle({ our_pilot_count: 58, their_pilot_count: 155 }))).toEqual({ key: 'outnumbered', factor: 2.7 })
        expect(pilot_odds(battle({ our_pilot_count: 26, their_pilot_count: 5 }))).toEqual({ key: 'outnumbering', factor: 5.2 })
        expect(pilot_odds(battle({ our_pilot_count: 14, their_pilot_count: 20 })).key).toBe('even')
        expect(pilot_odds(battle({ our_pilot_count: 0, their_pilot_count: 0 })).key).toBe('even')
        expect(our_share(battle({ our_pilot_count: 25, their_pilot_count: 75 }))).toBe(25)
    })
})

describe('battle_tags', () => {
    it('orders every tag at once', () => {
        const everything = battle({
            source: 'report', third_party: true, undisclosed_phase: true, mixed_sides: true,
            npsi: true, sides_known: false, near_battle: { id: 9, started_at: '2026-12-13T18:37:00Z', allies: [] },
        })
        expect(battle_tags(everything)).toEqual(['not_us', 'undisclosed', 'near', 'sides_unknown'])
        const ours = battle({ source: 'report', undisclosed_phase: true, mixed_sides: true, npsi: true, sides_known: false })
        expect(battle_tags(ours)).toEqual(['undisclosed', 'mixed', 'npsi', 'sides_unknown'])
    })

    it('flags unknown sides only on reports', () => {
        expect(battle_tags(battle({ sides_known: false }))).toEqual([])
        expect(battle_tags(battle({ source: 'report', sides_known: false }))).toEqual(['sides_unknown'])
    })

    it('marks large and huge battles as major', () => {
        expect(is_major(battle({ size: 'medium' }))).toBe(false)
        expect(is_major(battle({ size: 'large' }))).toBe(true)
        expect(is_major(battle({ size: 'huge' }))).toBe(true)
    })
})

describe('isk_bar', () => {
    it('scales by log from 100M to the largest', () => {
        expect(isk_bar(109_500_000_000, 109_500_000_000)).toBe(100)
        expect(isk_bar(0, 109_500_000_000)).toBe(0)
        expect(isk_bar(50_000_000, 109_500_000_000)).toBe(4)
        const mid = isk_bar(7_000_000_000, 109_500_000_000)
        expect(mid).toBeGreaterThan(40)
        expect(mid).toBeLessThan(80)
    })
})

describe('br_links and the near line', () => {
    it('lists each system and hour in fighting order', () => {
        const links = br_links(battle({
            systems: [
                { solar_system_id: 1, solar_system_name: 'G-5EN2', started_at: '2026-12-12T19:05:00Z', brtools_url: 'a', links: [{ hour: '2026-12-12T19:00:00Z', url: 'a' }, { hour: '2026-12-12T20:00:00Z', url: 'b' }] },
                { solar_system_id: 2, solar_system_name: '9-F0B2', started_at: '2026-12-12T19:40:00Z', brtools_url: 'c', links: [{ hour: '2026-12-12T19:00:00Z', url: 'c' }] },
            ] as CampaignBattle['systems'],
        }))
        expect(links.map((link) => [link.system_name, link.url])).toEqual([['G-5EN2', 'a'], ['G-5EN2', 'b'], ['9-F0B2', 'c']])
    })

    it('falls back to the battle link', () => {
        expect(br_links(battle({ brtools_url: 'x' })).map((link) => link.url)).toEqual(['x'])
    })

    it('words the near line for a third party beside us', () => {
        const near = battle({ third_party: true, near_battle: { id: 9, started_at: '2026-12-13T18:37:00Z', allies: [] } })
        expect(near_text(near, (key: string) => key === 'campaigns.battles.near_line' ? 'Next to our fight at ~TIME' : key)).toBe('Next to our fight at 18:37')
        expect(near_text(battle(), t)).toBe('')
    })

    it('summarises a report with unknown sides', () => {
        const text = battle_summary(battle({ source: 'report', sides_known: false }), t, () => '7.0B')
        expect(text).toBe('G-5EN2 · campaigns.battles.sides_unknown · 7.0B campaigns.battles.we_destroyed · campaigns.battles.tag.sides_unknown')
    })
})
