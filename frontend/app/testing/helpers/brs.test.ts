import { describe, expect, it } from 'vitest'
import type { BattleReportSide } from '@dtypes/api.minmatar.org'
import { battle_date, battle_place, hull_classes, team_composition, report_title, side_color, SIDE_COLORS, sides_from_form, top_group } from '@helpers/brs'

const totals = { pilots: 2, damage: 0, ships_lost: 1, pods_lost: 0, isk_lost: 10, isk_destroyed: 0, efficiency: null }

function side(overrides: Partial<BattleReportSide> = {}): BattleReportSide {
    return {
        index: 0,
        name: 'Minmatar Fleet',
        ours: true,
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
    it('picks the group with the most pilots for the side logo', () => {
        expect(top_group(side())?.name).toBe('Big')
        expect(top_group(side({ groups: [] }))).toBeNull()
    })

    it('wraps side colours past the palette', () => {
        expect(side_color(0)).toBe(SIDE_COLORS[0])
        expect(side_color(SIDE_COLORS.length)).toBe(SIDE_COLORS[0])
    })

    it('lists hulls by class, biggest class first, without surviving pods', () => {
        const classes = hull_classes(side(), type_id => GROUPS[type_id ?? 0] ?? 'Other')
        expect(classes.map(entry => entry.name)).toEqual(['Logistics', 'Frigate'])
        expect(classes[1].hulls[0]).toMatchObject({ name: 'Rifter', flown: 2, lost: 1 })
    })

    it('names an untitled report after its systems', () => {
        expect(report_title({ title: '', systems: [{ name: 'Dal' }, { name: 'Lantorn' }] }, 'Battle in {systems}', 'BR')).toBe('Battle in Dal, Lantorn')
        expect(report_title({ title: 'Dal brawl', systems: [] }, 'x', 'BR')).toBe('Dal brawl')
        expect(report_title({ title: '', systems: [], fights: [{ systems: [{ name: 'Dal' }] }] }, 'Battle in {systems}', 'BR')).toBe('Battle in Dal')
        expect(report_title({ title: '', systems: [] }, 'x', 'BR')).toBe('BR')
    })

    it('lists a team\'s alliances with their corporations, biggest first', () => {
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
        expect(battle_date('2026-09-19T23:59:00Z')).toBe('19 Sep 2026')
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
