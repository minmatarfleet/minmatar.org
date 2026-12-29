import type { WarzoneIssue } from './types'
import {
    AMARR_FLEET,
    AMARR_SMALL_GANG,
    AMARR_SOLO,
    BOARDS_SAMPLED_KILLS,
    BOARDS_SAMPLED_KILLS_VS,
    BOARDS_TOTAL_ISK,
    BOARDS_TOTAL_ISK_VS,
    FRONTS,
    GROUPS,
    MINMATAR_FLEET,
    MINMATAR_SMALL_GANG,
    MINMATAR_SOLO,
    SCOREBOARD_STATS,
    SHIPS_FLEET,
    SHIPS_SMALL_GANG,
    SHIPS_SOLO,
    SYSTEM_STATS,
    TRAFFIC,
} from './yc128-11-boards'

export const SLUG = 'yc128-11' as const
export const PERMALINK_PATH = `/warzone/${SLUG}/` as const
export const LATEST_PATH = '/warzone/' as const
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

const AMAMAKE_ZKILL = 'https://zkillboard.com/system/30002537/'
const AMAMAKE_BATTLE = 'https://zkillboard.com/related/30002537/202611051900/'

export const YC128_11: WarzoneIssue = {
    slug: SLUG,
    permalink_path: PERMALINK_PATH,
    cover_image: COVER_IMAGE,
    published_at: new Date('2026-11-30T00:00:00Z'),
    period_utc: '1–30 Nov 2026 EVE time',
    previous_period_label: 'October',
    esi_as_of: '30 Nov 2026',
    who_won: 'Minmatar took three systems. Amamake cost 3.9 trillion.',
    opening:
        'November ended 30 systems Minmatar, 40 Amarr, three more Minmatar systems than October. Minmatar took Ardar, Lantorn, and Eytjangard. Amarr took Huola back from the Angel Cartel on the first. Kamela changed hands four times and finished Amarr. On the fifth, nullsec came to Amamake and 3.9 trillion ISK died in six hours. That night is the focus below.',
    sampled_ships: BOARDS_SAMPLED_KILLS,
    sampled_isk: BOARDS_TOTAL_ISK,
    sampled_ships_vs: BOARDS_SAMPLED_KILLS_VS,
    sampled_isk_vs: BOARDS_TOTAL_ISK_VS,
    focus_name: 'Amamake',
    occupancy_changes: 18,
    occupancy_net_amarr: -2,
    systems_that_moved: 4,
    occupancy_dek:
        'Four systems finished in new hands, and the month ended 30 Minmatar, 40 Amarr. Minmatar took Ardar, Lantorn, and Eytjangard. Amarr took Huola back from the Angel Cartel. Arnher, Evati, Hofjaldgund, Ezzara, and Kamela all changed hands and finished where they started. Kamela went to the Angel Cartel on the twenty-sixth, to Minmatar on the twenty-seventh, and back to Amarr on the thirtieth.',
    scoreboard: [
        {
            militia: 'minmatar',
            occupancy_net: 3,
            systems_held: SCOREBOARD_STATS.minmatar.systems,
            enlisted_pilots: SCOREBOARD_STATS.minmatar.pilots,
            enlisted_pilots_label: count_label(SCOREBOARD_STATS.minmatar.pilots),
            active_pilots: SCOREBOARD_STATS.minmatar.active_pilots,
            active_pilots_label: SCOREBOARD_STATS.minmatar.active_pilots.toLocaleString('en-US'),
            active_pilots_vs: SCOREBOARD_STATS.minmatar.active_pilots_vs,
            kills: SCOREBOARD_STATS.minmatar.kills,
            kills_vs: SCOREBOARD_STATS.minmatar.kills_vs,
            victory_points_last_week: SCOREBOARD_STATS.minmatar.victory_points_last_week,
            victory_points_last_week_label: count_label(SCOREBOARD_STATS.minmatar.victory_points_last_week),
        },
        {
            militia: 'amarr',
            occupancy_net: -2,
            systems_held: SCOREBOARD_STATS.amarr.systems,
            enlisted_pilots: SCOREBOARD_STATS.amarr.pilots,
            enlisted_pilots_label: count_label(SCOREBOARD_STATS.amarr.pilots),
            active_pilots: SCOREBOARD_STATS.amarr.active_pilots,
            active_pilots_label: SCOREBOARD_STATS.amarr.active_pilots.toLocaleString('en-US'),
            active_pilots_vs: SCOREBOARD_STATS.amarr.active_pilots_vs,
            kills: SCOREBOARD_STATS.amarr.kills,
            kills_vs: SCOREBOARD_STATS.amarr.kills_vs,
            victory_points_last_week: SCOREBOARD_STATS.amarr.victory_points_last_week,
            victory_points_last_week_label: count_label(SCOREBOARD_STATS.amarr.victory_points_last_week),
        },
    ],
    fights: [
        {
            system: 'Amamake',
            date_label: '5 Nov',
            dek: 'Nullsec came to the freeport. From 18:00 to midnight, Amamake lost 2,442 ships and 3.9 trillion ISK, most of it in capitals.',
            ships: system_stat('Amamake').ships,
            isk_label: system_stat('Amamake').isk_label,
            vs_last_month: system_stat('Amamake').vs_last_month,
            links: [
                { href: AMAMAKE_BATTLE, label: 'Battle' },
                { href: AMAMAKE_ZKILL, label: 'zKill' },
            ],
        },
    ],
    occupancy: [
        {
            date_label: '1 Nov',
            system: 'Huola',
            taken_by: 'amarr',
            previous_owner: 'angel',
            ships: system_stat('Huola').ships,
            vs_last_month: system_stat('Huola').vs_last_month,
            isk_label: system_stat('Huola').isk_label,
            holds_today: system_stat('Huola').holds_today,
            dotlan_href: 'https://evemaps.dotlan.net/system/Huola',
            zkill_href: 'https://zkillboard.com/system/30003067/',
        },
        {
            date_label: '4 Nov',
            system: 'Ardar',
            taken_by: 'minmatar',
            previous_owner: 'amarr',
            ships: system_stat('Ardar').ships,
            vs_last_month: system_stat('Ardar').vs_last_month,
            isk_label: system_stat('Ardar').isk_label,
            holds_today: system_stat('Ardar').holds_today,
            dotlan_href: 'https://evemaps.dotlan.net/system/Ardar',
            zkill_href: 'https://zkillboard.com/system/30002058/',
        },
        {
            date_label: '5 Nov',
            system: 'Lantorn',
            taken_by: 'minmatar',
            previous_owner: 'amarr',
            ships: system_stat('Lantorn').ships,
            vs_last_month: system_stat('Lantorn').vs_last_month,
            isk_label: system_stat('Lantorn').isk_label,
            holds_today: system_stat('Lantorn').holds_today,
            dotlan_href: 'https://evemaps.dotlan.net/system/Lantorn',
            zkill_href: 'https://zkillboard.com/system/30002540/',
        },
        {
            date_label: '11 Nov',
            system: 'Eytjangard',
            taken_by: 'minmatar',
            previous_owner: 'amarr',
            ships: system_stat('Eytjangard').ships,
            vs_last_month: system_stat('Eytjangard').vs_last_month,
            isk_label: system_stat('Eytjangard').isk_label,
            holds_today: system_stat('Eytjangard').holds_today,
            dotlan_href: 'https://evemaps.dotlan.net/system/Eytjangard',
            zkill_href: 'https://zkillboard.com/system/30002085/',
        },
    ],
    system_stats: [...SYSTEM_STATS],
    traffic: TRAFFIC,
    traffic_footnote:
        'Busiest systems by ships destroyed in November, across all 70 warzone systems. Source: zKillboard per-system API, capsules removed.',
    fronts: [
        {
            name: 'Minmatar front',
            regions: 'Heimatar and Metropolis',
            occupancy_label: '9 occupancy changes',
            ships: FRONTS.minmatar.ships,
            ships_label: FRONTS.minmatar.ships_label,
            ships_vs: FRONTS.minmatar.ships_vs,
            hottest_system: FRONTS.minmatar.hottest_system,
            dek: 'Heimatar and Metropolis. About 36,000 of the month\'s 42,000 ships died here. Amamake lost 11,426, and Siseide next door lost 5,718, three times its October count. Minmatar took Ardar, Lantorn, and Eytjangard. Arnher, Evati, and Hofjaldgund each changed hands twice and finished where they started.',
        },
        {
            name: 'Amarr front',
            regions: 'Devoid and The Bleak Lands',
            occupancy_label: '9 occupancy changes',
            ships: FRONTS.amarr.ships,
            ships_label: FRONTS.amarr.ships_label,
            ships_vs: FRONTS.amarr.ships_vs,
            hottest_system: FRONTS.amarr.hottest_system,
            dek: 'Devoid and The Bleak Lands. Kourmonen was again the busiest system here, at 1,534 ships. Amarr took Huola back from the Angel Cartel on the first. Ezzara and Kamela each went to the Angel Cartel, back to Amarr, to Minmatar, and to Amarr again. Kamela\'s last flip was on the thirtieth.',
        },
    ],
    focus: {
        title: 'Amamake: 3.9T down',
        window_label: '5 Nov · 18:00–00:00',
        section_dek:
            'One story that would not fit a normal issue: six hours in Amamake on the fifth, when nullsec brought its capitals and 3.9 trillion ISK died.',
        cta_label: 'The battle on zKillboard',
        dek: [
            'Thursday the fifth. From 18:00 to midnight EVE time, Amamake lost 2,442 ships. 5,321 pilots were on the mails, and 266 of them were militia. The most mails had Goonswarm Federation, Brave Collective, The Initiative. and Escalate. on them.',
            'Most of the ISK died between 18:00 and 21:00. 281 Zirnitras went down, and 155 Revelations and Revelation Navy Issues. The biggest single loss was a Salvation at 18:27, 15.3 billion, flown for Goonswarm Federation. Minmatar Fleet was on 141 of the kills and lost 35 ships.',
        ],
        ships: 2_442,
        isk: 3_914_679_806_639,
        unique_pilots: 5_321,
        flip_label: '5 Nov',
        minmatar_pilots: 178,
        minmatar_ships: 97,
        amarr_pilots: 88,
        amarr_ships: 61,
        amarr_isk: 34_360_148_161,
        minmatar_isk: 38_923_535_957,
        other_ships: 2_284,
        other_isk: 3_841_396_122_519,
        engagement_mix: [
            { label: 'Fleet (11+)', value: 1_829 },
            { label: 'Small gang (2–10)', value: 443 },
            { label: 'Solo', value: 170 },
        ],
        small_gang_kills: 443,
        closing: 'GFs all, until the next one.',
        links: [
            { href: AMAMAKE_BATTLE, label: 'Battle on zKillboard' },
            { href: AMAMAKE_ZKILL, label: 'Amamake on zKillboard' },
        ],
        campaign_path: AMAMAKE_BATTLE,
    },
    fleet: {
        tracked_fleets: 0,
        untracked_forms_lower_bound: 0,
        largest_public_pickup: 0,
        dek: 'Minmatar Fleet was on 141 kills in the 5 Nov Amamake fight. Character-level boards and Discord ping internals stay off this page.',
    },
    pilots: {
        scope: 'Killmails appeared on as attacker across the warzone systems in November, from zKillboard. Solo is only one character on the killmail. Small gang, 2-10 pilots. Fleets have 25+ characters involved.',
        boards: [
            { title: 'Solo', minmatar: MINMATAR_SOLO, amarr: AMARR_SOLO },
            { title: 'Small gang', minmatar: MINMATAR_SMALL_GANG, amarr: AMARR_SMALL_GANG },
            { title: 'Fleets', minmatar: MINMATAR_FLEET, amarr: AMARR_FLEET },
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
                text: 'A Thrasher or a Punisher is enough to start. Amamake, the freeport in the middle of the warzone, is where both militias shop for hulls and fits.',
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
                text: 'Minmatar Fleet forms every day across all timezones, with public pickups on the big pushes. Hop in a fleet and you are never far from a fight.',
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
            text: 'Every ship kill in the Amarr–Minmatar faction-warfare systems for the month, from zKillboard, with capsules and NPC-only kills removed.',
        },
        {
            label: 'Month over month',
            text: 'Deltas compare the same measure against the prior month.',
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
