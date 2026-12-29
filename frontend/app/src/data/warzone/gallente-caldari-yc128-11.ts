import type { WarzoneHolderId, WarzoneIssue } from './types'
import {
    BOARDS_SAMPLED_KILLS,
    BOARDS_SAMPLED_KILLS_VS,
    BOARDS_TOTAL_ISK,
    BOARDS_TOTAL_ISK_VS,
    CALDARI_FLEET,
    CALDARI_SMALL_GANG,
    CALDARI_SOLO,
    FRONTS,
    GALLENTE_FLEET,
    GALLENTE_SMALL_GANG,
    GALLENTE_SOLO,
    GROUPS,
    SCOREBOARD_STATS,
    SHIPS_FLEET,
    SHIPS_SMALL_GANG,
    SHIPS_SOLO,
    SYSTEM_STATS,
    TRAFFIC,
} from './gallente-caldari-yc128-11-boards'

export const SLUG = 'gallente-caldari-yc128-11' as const
export const PERMALINK_PATH = `/warzone/${SLUG}/` as const
export const COVER_IMAGE = '/images/warzone-cover.jpg'

/** Compact count label: 1_118_133 -> "1.12M", 34_527 -> "34.5k". */
function count_label(value: number): string {
    if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`
    if (value >= 1_000) return `${(value / 1_000).toFixed(1)}k`
    return String(value)
}

const STAT_BY_NAME = new Map(SYSTEM_STATS.map((row) => [row.system, row]))
type SystemName = (typeof SYSTEM_STATS)[number]['system']
function system_stat(name: SystemName) {
    const row = STAT_BY_NAME.get(name)
    if (!row) throw new Error(`No warzone stats for system ${name}`)
    return row
}

function occupancy_row(
    date_label: string,
    system: SystemName,
    taken_by: WarzoneHolderId,
    previous_owner: WarzoneHolderId,
) {
    const stat = system_stat(system)
    return {
        date_label,
        system,
        taken_by,
        previous_owner,
        ships: stat.ships,
        vs_last_month: stat.vs_last_month,
        isk_label: stat.isk_label,
        holds_today: stat.holds_today,
        dotlan_href: `https://evemaps.dotlan.net/system/${system}`,
        zkill_href: `https://zkillboard.com/system/${stat.system_id}/`,
    }
}

export const GALLENTE_CALDARI_YC128_11: WarzoneIssue = {
    slug: SLUG,
    permalink_path: PERMALINK_PATH,
    cover_image: COVER_IMAGE,
    published_at: new Date('2026-11-30T00:00:00Z'),
    period_utc: '1–30 Nov 2026 EVE time',
    previous_period_label: 'October',
    esi_as_of: '7 Dec 2026',
    zone: 'gallente-caldari',
    who_won: 'Caldari took seven systems, Gallente six. Renarelle cost 215 billion.',
    opening:
        'November ended 25 systems Gallente, 64 Caldari, and Sujarento with the Guristas. Caldari took Aldranette, Evaulon, Kedama, Nagamanen, Nennamaila, Nisuwa, and Oto. Gallente took Aubenall, Eugales, Frarie, Moclinamaud, Notoras, and Renarelle. Four of those were systems Caldari took in October, and Kedama and Nisuwa went back the other way. Renarelle was the busiest system in the warzone, 2,907 ships.',
    sampled_ships: BOARDS_SAMPLED_KILLS,
    sampled_ships_vs: BOARDS_SAMPLED_KILLS_VS,
    sampled_isk: BOARDS_TOTAL_ISK,
    sampled_isk_vs: BOARDS_TOTAL_ISK_VS,
    occupancy_changes: 26,
    occupancy_net_amarr: 0,
    systems_that_moved: 14,
    occupancy_dek:
        'Fourteen systems finished in new hands, and the month ended 25 Gallente, 64 Caldari. Caldari took seven and Gallente six. Sujarento went to the Guristas on the thirtieth and is Gallente again since; Notoras is back with Caldari. Abune, Alparena, Okkamon, and Kehjari changed hands and ended where they began. Okkamon and Kehjari each spent a day or two with the Guristas.',
    scoreboard: [
        {
            militia: 'gallente',
            occupancy_net: -2,
            systems_held: SCOREBOARD_STATS.gallente.systems,
            enlisted_pilots: SCOREBOARD_STATS.gallente.pilots,
            enlisted_pilots_label: count_label(SCOREBOARD_STATS.gallente.pilots),
            active_pilots: SCOREBOARD_STATS.gallente.active_pilots,
            active_pilots_label: SCOREBOARD_STATS.gallente.active_pilots.toLocaleString('en-US'),
            active_pilots_vs: SCOREBOARD_STATS.gallente.active_pilots_vs,
            kills: SCOREBOARD_STATS.gallente.kills,
            kills_vs: SCOREBOARD_STATS.gallente.kills_vs,
            victory_points_last_week: SCOREBOARD_STATS.gallente.victory_points_last_week,
            victory_points_last_week_label: count_label(SCOREBOARD_STATS.gallente.victory_points_last_week),
        },
        {
            militia: 'caldari',
            occupancy_net: 1,
            systems_held: SCOREBOARD_STATS.caldari.systems,
            enlisted_pilots: SCOREBOARD_STATS.caldari.pilots,
            enlisted_pilots_label: count_label(SCOREBOARD_STATS.caldari.pilots),
            active_pilots: SCOREBOARD_STATS.caldari.active_pilots,
            active_pilots_label: SCOREBOARD_STATS.caldari.active_pilots.toLocaleString('en-US'),
            active_pilots_vs: SCOREBOARD_STATS.caldari.active_pilots_vs,
            kills: SCOREBOARD_STATS.caldari.kills,
            kills_vs: SCOREBOARD_STATS.caldari.kills_vs,
            victory_points_last_week: SCOREBOARD_STATS.caldari.victory_points_last_week,
            victory_points_last_week_label: count_label(SCOREBOARD_STATS.caldari.victory_points_last_week),
        },
    ],
    fights: [],
    occupancy: [
        occupancy_row('5 Nov', 'Nagamanen', 'caldari', 'gallente'),
        occupancy_row('6 Nov', 'Notoras', 'gallente', 'caldari'),
        occupancy_row('7 Nov', 'Aldranette', 'caldari', 'gallente'),
        occupancy_row('8 Nov', 'Nennamaila', 'caldari', 'gallente'),
        occupancy_row('8 Nov', 'Evaulon', 'caldari', 'gallente'),
        occupancy_row('9 Nov', 'Frarie', 'gallente', 'caldari'),
        occupancy_row('9 Nov', 'Eugales', 'gallente', 'caldari'),
        occupancy_row('11 Nov', 'Oto', 'caldari', 'gallente'),
        occupancy_row('11 Nov', 'Aubenall', 'gallente', 'caldari'),
        occupancy_row('13 Nov', 'Kedama', 'caldari', 'gallente'),
        occupancy_row('14 Nov', 'Moclinamaud', 'gallente', 'caldari'),
        occupancy_row('19 Nov', 'Renarelle', 'gallente', 'caldari'),
        occupancy_row('27 Nov', 'Nisuwa', 'caldari', 'gallente'),
        occupancy_row('30 Nov', 'Sujarento', 'guristas', 'gallente'),
    ],
    system_stats: [...SYSTEM_STATS],
    traffic: TRAFFIC,
    traffic_footnote:
        'Busiest systems by ships destroyed in November, across all 90 warzone systems. Source: zKillboard per-system API, capsules removed.',
    fronts_dek: 'The warzone has two halves. This month the fighting split almost evenly between them.',
    fronts: [
        {
            name: 'Gallente front',
            regions: 'Placid, Essence, and Verge Vendor',
            occupancy_label: '11 occupancy changes',
            ships: FRONTS.gallente.ships,
            ships_vs: FRONTS.gallente.ships_vs,
            ships_label: FRONTS.gallente.ships_label,
            hottest_system: FRONTS.gallente.hottest_system,
            dek: 'Placid, Essence, and Verge Vendor. Renarelle led the warzone, 2,907 ships and 215 billion, and finished Gallente from the nineteenth. Eleven systems changed hands here. Gallente took back Aubenall, Eugales, Frarie, and Moclinamaud, and took Renarelle. Caldari took Aldranette and Evaulon. Abune and Alparena flipped and flipped back.',
        },
        {
            name: 'Caldari front',
            regions: 'Black Rise and The Citadel',
            occupancy_label: '15 occupancy changes',
            ships: FRONTS.caldari.ships,
            ships_vs: FRONTS.caldari.ships_vs,
            ships_label: FRONTS.caldari.ships_label,
            hottest_system: FRONTS.caldari.hottest_system,
            dek: 'Black Rise and The Citadel. Tama led this side again, 2,761 ships. Fifteen systems changed hands here. Caldari took Kedama, Nagamanen, Nennamaila, Nisuwa, and Oto. Gallente took Notoras. Okkamon and Kehjari changed hands four times each and finished Caldari. Most of Oto\'s 480 billion is one Raiju that zKillboard valued at 463 billion.',
        },
    ],
    fleet: {
        tracked_fleets: 0,
        untracked_forms_lower_bound: 0,
        largest_public_pickup: 0,
        dek: 'No single public formup is called out this month. Character-level boards and Discord ping internals stay off this page.',
    },
    pilots: {
        scope: 'Killmails appeared on as attacker across the warzone systems in November, from zKillboard. Solo is only one character on the killmail. Small gang, 2-10 pilots. Fleets have 25+ characters involved.',
        boards: [
            { title: 'Solo', gallente: GALLENTE_SOLO, caldari: CALDARI_SOLO },
            { title: 'Small gang', gallente: GALLENTE_SMALL_GANG, caldari: CALDARI_SMALL_GANG },
            { title: 'Fleets', gallente: GALLENTE_FLEET, caldari: CALDARI_FLEET },
        ],
    },
    top_ships: {
        boards: [
            { title: 'Solo', ships: SHIPS_SOLO },
            { title: 'Small gang', ships: SHIPS_SMALL_GANG },
            { title: 'Fleets', ships: SHIPS_FLEET },
        ],
    },
    groups: {
        scope: 'Alliances, or corporations flying without one, ranked by killmails in the warzone. Only groups with more than half of their November kills inside the warzone are listed, so nullsec blocs passing through do not crowd out the people who live here.',
        rows: GROUPS,
    },
    get_involved: {
        steps: [
            {
                title: 'Buy a Ship',
                text: 'A Tristan or a Hookbill is enough to start. Renarelle, Tama, and Heydieles are where most of the hulls die.',
                href: '/learning/guides/navy-frigate-guide/',
                label: 'Starter hulls',
            },
            {
                title: 'Run a Complex',
                text: 'A complex is a site. Run it and the contested bar moves; at 100% the system can change hands. Most of the fighting is still small gang and solo.',
                href: '/learning/guides/faction-warfare-plexing/',
                label: 'How plexing works',
            },
            {
                title: 'Join a Fleet',
                text: 'Public fleets run on both sides of this warzone. Hop in a fleet and you are never far from a fight.',
                href: '/learning/guides/new-player-fleet-guide/',
                label: 'Your first fleet',
            },
        ],
        actions: [
            { href: 'https://discord.com/invite/3hZfahmkFx', label: 'Join Militia Discord' },
        ],
        featured_guides: [
            'faction-warfare-basics',
            'navy-destroyer-metagame',
            'navy-frigate-guide',
        ],
    },
    methodology: [
        {
            label: 'Destruction',
            text: 'Every ship kill in the Gallente–Caldari faction-warfare systems for the month, from zKillboard, with capsules and NPC-only kills removed.',
        },
        {
            label: 'Month over month',
            text: 'Arrows compare the same measure against October.',
        },
        {
            label: 'Rankings',
            text: 'Pilots, ships, and groups are ranked by killmails in those systems.',
        },
        {
            label: 'Standings',
            text: 'Systems held is the month-end count, scored from Dotlan occupancy history. Enlisted pilots, and kills and victory points, are live empire-wide ESI figures from the most recent week.',
        },
        {
            label: 'Occupancy',
            text: 'Scored from Dotlan system history; the holder shown for each system is its live ESI occupier.',
        },
    ],
}
