// Test data for the Features/Fleets battle report (/brs) stories.
// Typed with the API's own types, so `npm run check` fails when the schema changes.
import type { BattleReport, BattleReportSide } from '@dtypes/api.minmatar.org'

const totals = (pilots: number, isk_lost: number, efficiency: number | null = null): BattleReportSide['totals'] => ({
    pilots, damage: pilots * 41_000, ships_lost: Math.round(pilots / 4), pods_lost: 0, isk_lost, isk_destroyed: 0, efficiency,
})

type Pilot = BattleReportSide['pilots'][number]
const pilot = (character_id: number, name: string, group_id: number, ships: Pilot['ships'], damage: number, kills: number): Pilot => ({
    character_id,
    name,
    corporation_id: 98000000 + (character_id % 3),
    corporation_name: `Corporation ${character_id % 3 + 1}`,
    alliance_id: group_id,
    alliance_name: '',
    group_id,
    ships,
    kills,
    damage,
})

type Group = BattleReportSide['groups'][number]
const side = (index: number, name: string, group_id: number, pilots: number, isk_lost: number, efficiency: number | null = null, roster: Pilot[] = [], more_groups: Group[] = []): BattleReportSide => ({
    index,
    name,
    ours: index === 0,
    stance: index === 0 ? 'us' : index === 1 ? 'them' : 'other',
    totals: totals(pilots, isk_lost, efficiency),
    groups: [{ id: group_id, kind: 'alliance', name, pilots, ships_lost: 0, isk_lost, bloc: null }, ...more_groups],
    pilots: roster,
})

const group = (id: number, name: string, pilots: number): Group => ({ id, kind: 'alliance', name, pilots, ships_lost: 0, isk_lost: 0, bloc: null })

export const brs_two_sides: BattleReportSide[] = [
    side(0, 'Minmatar Fleet Alliance', 99011978, 290, 31_000_000_000, 65, [
        pilot(2112000001, 'Grus Sun-Stealer', 99011978, [{ type_id: 644, name: 'Typhoon', lost: true, killmail_id: 131000001 }, { type_id: 670, name: 'Capsule', lost: false, killmail_id: null }], 1_200_000, 14),
        pilot(2112000002, 'Ivy dog', 99011978, [{ type_id: 644, name: 'Typhoon', lost: false, killmail_id: null }], 2_400_000, 31),
    ]),
    side(1, 'Slide On Contact', 99012122, 169, 57_500_000_000, 35, [
        pilot(2112000003, 'Kara Corvinus', 99012122, [{ type_id: 19720, name: 'Revelation', lost: true, killmail_id: 131000003 }], 900_000, 4),
        pilot(2112000004, 'Fallen Aurora', 99012122, [{ type_id: 642, name: 'Apocalypse', lost: true, killmail_id: 131000002 }, { type_id: 24692, name: 'Abaddon', lost: false, killmail_id: null }], 600_000, 2),
    ]),
]

/** A campaign's report: our allies are team B and the enemy team C. */
export const brs_with_allies: BattleReportSide[] = [
    brs_two_sides[0],
    { ...side(1, 'Allies', 99010079, 24, 1_000_000_000), stance: 'other' },
    { ...brs_two_sides[1], index: 2 },
]

/** A fight we weren't in. */
export const brs_without_us: BattleReportSide[] = brs_two_sides.map(team => ({ ...team, ours: false, stance: 'other' }))

/** Team B brings eight groups: its list scrolls after five and a half. */
export const brs_many_groups: BattleReportSide[] = [
    brs_two_sides[0],
    {
        ...brs_two_sides[1],
        groups: [
            ...brs_two_sides[1].groups,
            group(99003581, 'Fraternity.', 40), group(1354830081, 'Goonswarm Federation', 31), group(99005338, 'Pandemic Horde', 22),
            group(498125261, 'Test Alliance Please Ignore', 16), group(99001317, 'Banderlogs Alliance', 9), group(99010079, 'Brave United', 6),
            group(99009163, 'Dracarys.', 4),
        ],
    },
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

/** brs_two_sides' losses, out of order: Team B's later loss is listed first. */
export const brs_killmails: BattleReport['killmails'] = [
    mail(131000003, 5, 'Kara Corvinus', 'Revelation', 19720, 1, 2_400_000_000, 'Lantorn'),
    mail(131000001, 0, 'Grus Sun-Stealer', 'Typhoon', 644, 0, 310_000_000),
    mail(131000002, 2, 'Fallen Aurora', 'Apocalypse', 642, 1, 280_000_000),
]
