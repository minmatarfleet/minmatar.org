import { describe, expect, it } from 'vitest'
import type { BattleReportSide } from '@dtypes/api.minmatar.org'
import { battle_place, hull_classes, is_fighter_group, ship_summary, team_composition, report_title, side_colors, SIDE_COLORS, OTHER_SIDE_COLORS, OUR_COLOR, ENEMY_COLOR, sides_from_form } from '@helpers/brs'

const totals = { pilots: 2, damage: 0, ships_lost: 1, pods_lost: 0, isk_lost: 10, isk_destroyed: 0, efficiency: null }

function side(overrides: Partial<BattleReportSide> = {}): BattleReportSide {
    return {
        index: 0,
        name: 'Minmatar Fleet',
        ours: true,
        stance: 'us',
        totals,
        groups: [
            { id: 1, kind: 'alliance', name: 'Small', pilots: 2, ships_lost: 0, isk_lost: 0, bloc: null },
            { id: 2, kind: 'alliance', name: 'Big', pilots: 9, ships_lost: 1, isk_lost: 10, bloc: null },
        ],
        pilots: [
            {
                character_id: 10, name: 'A', corporation_id: null, corporation_name: '', alliance_id: 2, alliance_name: '', group_id: 2,
                ships: [
                    { type_id: 587, name: 'Rifter', lost: true, killmail_id: 1 },
                    { type_id: 670, name: 'Capsule', lost: false, killmail_id: null },
                ],
                kills: 0, damage: 0,
            },
            {
                character_id: 11, name: 'B', corporation_id: null, corporation_name: '', alliance_id: 2, alliance_name: '', group_id: 2,
                ships: [{ type_id: 587, name: 'Rifter', lost: false, killmail_id: null }, { type_id: 11971, name: 'Scythe', lost: false, killmail_id: null }],
                kills: 1, damage: 10,
            },
        ],
        ...overrides,
    } as BattleReportSide
}

const GROUPS: Record<number, string> = { 587: 'Frigate', 670: 'Capsule', 11971: 'Logistics' }

describe('brs helpers', () => {
    const stances = (...list: BattleReportSide['stance'][]) => list.map(stance => ({ stance }))

    it('colours us blue and the side we fought red, wherever they sit', () => {
        expect(side_colors(stances('us', 'them'))).toEqual([OUR_COLOR, ENEMY_COLOR])
        expect(side_colors(stances('them', 'us'))).toEqual([ENEMY_COLOR, OUR_COLOR])
        expect(OUR_COLOR).toContain('blue')
        expect(ENEMY_COLOR).toContain('red')
    })

    it('never gives a further side blue or red', () => {
        const colors = side_colors(stances('us', 'other', 'them', ...Array(9).fill('other')))
        expect(colors[2]).toBe(ENEMY_COLOR)
        const others = colors.filter((_, index) => index !== 0 && index !== 2)
        expect(others.slice(0, 2)).toEqual(OTHER_SIDE_COLORS.slice(0, 2))
        expect(others.filter(color => /blue|red/.test(color))).toEqual([])
    })

    it('colours by position when we were not in the fight, wrapping past the palette', () => {
        const colors = side_colors(stances(...Array(SIDE_COLORS.length + 1).fill('other')))
        expect(colors).toEqual([...SIDE_COLORS, SIDE_COLORS[0]])
    })

    it('lists hulls by class, biggest class first, without surviving pods', () => {
        const classes = hull_classes(side(), type_id => GROUPS[type_id ?? 0] ?? 'Other')
        expect(classes.map(entry => entry.name)).toEqual(['Logistics', 'Frigate'])
        expect(classes[1].hulls[0]).toMatchObject({ name: 'Rifter', flown: 2, lost: 1 })
    })

    it('sums the ISK each type lost and ranks types and classes both ways', () => {
        const mails = [
            { team: 0, ship_type_id: 587, isk: 5_000_000 },
            { team: 1, ship_type_id: 587, isk: 9_000_000 },
        ] as Parameters<typeof ship_summary>[1]
        const summary = ship_summary(side(), mails, type_id => GROUPS[type_id ?? 0] ?? 'Other')
        expect(summary.types.map(row => [row.name, row.group, row.flown, row.lost, row.isk])).toEqual([
            ['Rifter', 'Frigate', 2, 1, 5_000_000],
            ['Scythe', 'Logistics', 1, 0, 0],
        ])
        expect(summary.types[0]).toMatchObject({ bar: 100, isk_order: 0, flown_order: 0 })
        expect(summary.classes.map(row => [row.name, row.group, row.isk])).toEqual([['Frigate', '', 5_000_000], ['Logistics', '', 0]])
    })

    it('orders by flown apart from ISK when they disagree', () => {
        const mails = [{ team: 0, ship_type_id: 11971, isk: 80_000_000 }] as Parameters<typeof ship_summary>[1]
        const lost_scythe = side()
        lost_scythe.pilots[1].ships[1] = { ...lost_scythe.pilots[1].ships[1], lost: true, killmail_id: 2 }
        const summary = ship_summary(lost_scythe, mails, type_id => GROUPS[type_id ?? 0] ?? 'Other')
        const by = (key: 'isk_order' | 'flown_order') => [...summary.types].sort((a, b) => a[key] - b[key]).map(row => row.name)
        expect(by('isk_order')).toEqual(['Scythe', 'Rifter'])
        expect(by('flown_order')).toEqual(['Rifter', 'Scythe'])
    })

    it('leaves out what is_hull drops, and knows a fighter class', () => {
        const summary = ship_summary(side(), [], type_id => GROUPS[type_id ?? 0] ?? 'Other', type_id => type_id !== 11971)
        expect(summary.types.map(row => row.name)).toEqual(['Rifter'])
        expect(summary.classes.map(row => row.name)).toEqual(['Frigate'])
        expect(is_fighter_group('Light Fighter')).toBe(true)
        expect(is_fighter_group('Interdictor')).toBe(false)
        expect(is_fighter_group(undefined)).toBe(false)
    })

    it('names an untitled report after its systems', () => {
        expect(report_title({ title: '', systems: [{ name: 'Dal' }, { name: 'Lantorn' }] }, 'Battle in {systems}', 'BR')).toBe('Battle in Dal, Lantorn')
        expect(report_title({ title: 'Dal brawl', systems: [] }, 'x', 'BR')).toBe('Dal brawl')
        expect(report_title({ title: '', systems: [], fights: [{ systems: [{ name: 'Dal' }] }] }, 'Battle in {systems}', 'BR')).toBe('Battle in Dal')
        expect(report_title({ title: '', systems: [] }, 'x', 'BR')).toBe('BR')
    })

    it('lists the alliances of a team with their corporations, biggest first', () => {
        const groups = team_composition(side({
            pilots: [
                { character_id: 1, name: 'A', corporation_id: 5, corporation_name: 'Corp five', alliance_id: 2, alliance_name: 'Big', group_id: 2, ships: [], kills: 0, damage: 0 },
                { character_id: 2, name: 'B', corporation_id: 6, corporation_name: 'Corp six', alliance_id: 2, alliance_name: 'Big', group_id: 2, ships: [], kills: 0, damage: 0 },
                { character_id: 3, name: 'C', corporation_id: 6, corporation_name: 'Corp six', alliance_id: 2, alliance_name: 'Big', group_id: 2, ships: [], kills: 0, damage: 0 },
            ],
        }))
        expect(groups.map(group => group.name)).toEqual(['Big', 'Small'])
        expect(groups[0].corporations).toEqual([
            { id: 6, name: 'Corp six', pilots: 2 },
            { id: 5, name: 'Corp five', pilots: 1 },
        ])
    })

    it('titles a report after its system, its region, or several places', () => {
        const dal = { name: 'Dal' }, lantorn = { name: 'Lantorn' }
        expect(report_title({ title: '', systems: [dal], region: 'Placid' }, 'Battle in {systems}', 'BR', 'Multiple Locations')).toBe('Battle in Dal')
        expect(report_title({ title: '', systems: [dal, lantorn], region: 'Placid' }, 'Battle in {systems}', 'BR', 'Multiple Locations')).toBe('Battle in Placid')
        expect(report_title({ title: '', systems: [dal, lantorn], region: '' }, 'Battle in {systems}', 'BR', 'Multiple Locations')).toBe('Battle in Multiple Locations')
        expect(battle_place({ systems: [dal, lantorn], region: '' }, 'Multiple Locations')).toBe('Multiple Locations')
    })

    it('reads named sides and group moves from the edit form', () => {
        const form = new FormData()
        form.set('side_count', '3')
        form.set('side_name_0', ' Us ')
        form.set('side_name_1', 'Them')
        form.set('side_name_2', '')
        form.set('side_name_3', 'hidden')
        form.set('group_99', '2')
        form.set('group_98', '0')
        form.set('group_97', '7')
        expect(sides_from_form(form)).toEqual([
            { name: 'Us', groups: [98] },
            { name: 'Them', groups: [] },
            { name: '', groups: [99] },
        ])
    })
})
