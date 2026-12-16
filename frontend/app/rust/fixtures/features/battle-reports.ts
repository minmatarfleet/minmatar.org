// Test data for the Features/Fleets battle report (/brs) stories.
// Typed with the API's own types, so `npm run check` fails when the schema changes.
import type { BattleReport, BattleReportSide } from '@dtypes/api.minmatar.org'

const totals = (pilots: number, isk_lost: number): BattleReportSide['totals'] => ({
    pilots, damage: 0, ships_lost: 0, pods_lost: 0, isk_lost, isk_destroyed: 0, efficiency: null,
})

const side = (index: number, name: string, group_id: number, pilots: number, isk_lost: number): BattleReportSide => ({
    index,
    name,
    ours: index === 0,
    totals: totals(pilots, isk_lost),
    groups: [{ id: group_id, kind: 'alliance', name, pilots, ships_lost: 0, isk_lost, bloc: null }],
    pilots: [],
})

export const brs_two_sides: BattleReportSide[] = [
    side(0, 'Minmatar Fleet Alliance', 99011978, 290, 31_000_000_000),
    side(1, 'Slide On Contact', 99012122, 169, 57_500_000_000),
]

export const brs_many_sides: BattleReportSide[] = [
    ...brs_two_sides,
    side(2, 'Third party', 99003581, 81, 12_500_000_000),
    side(3, 'Late arrivals', 99005338, 45, 4_600_000_000),
    side(4, 'Everyone else', 1988009451, 5, 689_000_000),
]

type Mail = BattleReport['killmails'][number]
const mail = (id: number, minute: number, victim_name: string, ship_name: string, ship_type_id: number, team: number, isk: number, system_name = 'Dal'): Mail => ({
    id,
    time: `2026-09-19T17:${String(17 + minute).padStart(2, '0')}:00Z`,
    system_id: system_name === 'Dal' ? 30002541 : 30002540,
    system_name,
    ship_type_id,
    ship_name,
    victim_id: 2_100_000_000 + id,
    victim_name,
    victim_corporation_id: null,
    victim_alliance_id: null,
    victim_group_id: null,
    team,
    isk,
    pod: false,
    attackers: 12,
    final_blow: null,
})

export const brs_timeline_one_system: Pick<BattleReport, 'killmails' | 'systems'> = {
    systems: [{ id: 30002541, name: 'Dal' }],
    killmails: [
        mail(131000001, 0, 'Grus Sun-Stealer', 'Typhoon', 644, 0, 310_000_000),
        mail(131000002, 2, 'Fallen Aurora', 'Apocalypse', 642, 1, 280_000_000),
        mail(131000003, 5, 'Kara Corvinus', 'Revelation', 19720, 1, 2_400_000_000),
    ],
}

export const brs_timeline_two_systems: Pick<BattleReport, 'killmails' | 'systems'> = {
    systems: [{ id: 30002541, name: 'Dal' }, { id: 30002540, name: 'Lantorn' }],
    killmails: [
        mail(131000011, 1, 'Ivy dog', 'Typhoon', 644, 0, 300_000_000),
        mail(131000012, 9, 'babutta', 'Scorpion', 640, 1, 250_000_000, 'Lantorn'),
    ],
}
