/**
 * The Abyssal Deadspace ISK guide's English content: every line and figure
 * the section components under components/blocks/isk-guide/abyss/ render.
 * The wording and numbers are the approved wireframe's; change them there first.
 */
import type { IskSectionRef } from '@/data/isk-guides'
import { get_type_icon, get_type_render } from '@helpers/eve_image'
import type { IskHeroStat } from '@components/blocks/isk-guide/IskHero.astro'
import type { IskAltsCost, IskAltsRow, IskAltsRule } from '@components/blocks/isk-guide/IskAlts.astro'
import type { IskMathRow } from '@components/blocks/isk-guide/IskMath.astro'
import type { IskRead, IskVideo } from '@components/blocks/isk-guide/IskDeeper.astro'

export const ABYSS_SLUG = 'abyss'

const render = (type_id: number) => get_type_render(type_id, 512)
const icon = (type_id: number) => get_type_icon(type_id, 64)

export interface AbyssSectionHead {
    kicker: string
    title: string
    sub: string
}

export const abyss_sections: IskSectionRef[] = [
    { id: 'loop', title: 'How a run works' },
    { id: 'filaments', title: 'Read the filament' },
    { id: 'ships', title: 'Five ships to climb' },
    { id: 'rooms', title: 'Three rooms, one clock' },
    { id: 'group', title: 'Bring friends from T4' },
    { id: 'alts', title: 'One player, three accounts' },
    { id: 'math', title: 'Make your alts pay for themselves' },
    { id: 'safety', title: 'Keep the loot' },
    { id: 'deeper', title: 'Go deeper' },
]

export const abyss_heads: Record<string, AbyssSectionHead> = {
    loop: { kicker: 'The run', title: 'How a run works', sub: 'Repeat these four steps. The rest of this guide makes each one faster or safer.' },
    filaments: { kicker: 'Filaments', title: 'Read the filament', sub: 'The name tells you how hard the site is and what the space does to your ship.' },
    ships: { kicker: 'Ships', title: 'Five ships to climb', sub: 'Start in a frigate you can lose, and move up when losing it would not hurt. ISK an hour is per pilot.' },
    rooms: { kicker: 'Solo', title: 'Three rooms, one clock', sub: 'Run alone up to T3. Do the same four things in every room.' },
    group: { kicker: 'With friends', title: 'Bring friends from T4', sub: 'ISK an hour for each pilot. Below T4, grouping costs you money.' },
    alts: { kicker: 'Scale with alts', title: 'One player, three accounts', sub: 'Run the group sites on three of your own accounts and every cache is yours.' },
    math: {
        kicker: 'The math',
        title: 'Make your alts pay for themselves',
        sub: 'Multi-boxing is a system that saves you time. It’s not a second job. Run your accounts this way and you expand your income almost for free: less time farming, more time on grid.',
    },
    safety: { kicker: 'Getting home', title: 'Keep the loot', sub: 'You leave the site where you entered it. Make that spot safe.' },
    deeper: { kicker: 'Reference', title: 'Go deeper', sub: 'Videos from a first run to T5, then fits, room guides and logged runs.' },
}

// ---------------------------------------------------------------- hero

export const abyss_hero = {
    lede: 'Use a filament to jump into a pocket of three rooms. Clear them in 20 minutes and leave with the loot. One pilot in a Hookbill makes about 28M an hour, and friends and alts multiply that.',
    stats: [
        { icon: '/images/icons/48px-Doctrines.png', label: 'Solo', value: '28–77M', note: 'Hookbill in T1 to Hawk in T2' },
        { icon: '/images/icons/48px-Fleet.png', label: 'With friends', value: '114–191M', note: 'each, from T4 in threes' },
        { icon: '/images/icons/64px-Wallet.png', label: 'Three accounts', value: '342–573M', note: 'one player, every cache yours' },
    ] satisfies IskHeroStat[],
}

// ---------------------------------------------------------------- loop

export type AbyssLoopVisual = { kind: 'icon'; src: string } | { kind: 'rooms' } | { kind: 'timer' }

export interface AbyssLoopStep {
    step: string
    visual: AbyssLoopVisual
    big: string
    text: string
}

export const abyss_loop = {
    steps: [
        { step: '1 · Use a filament', visual: { kind: 'icon', src: icon(47762) }, big: '1 filament', text: 'Activate it in your cargo. It takes your ship into a pocket.' },
        { step: '2 · Clear three rooms', visual: { kind: 'rooms' }, big: '3 rooms', text: 'Each has rats, a loot cache and a gate to the next.' },
        { step: '3 · Beat the clock', visual: { kind: 'timer' }, big: '20 min', text: 'For all three rooms. At 0:00 you lose the ship and the pod.' },
        { step: '4 · Sell the loot', visual: { kind: 'icon', src: icon(48121) }, big: 'Loot', text: 'Paste it into our buyback for an instant offer.' },
    ] satisfies AbyssLoopStep[],
    total: [
        { label: 'Per run, Hookbill in T1 Dark', value: '~4.7M' },
        { label: '10-minute runs an hour', value: '6' },
        { label: 'An hour', value: '~28M' },
    ],
}

// ---------------------------------------------------------------- filaments

export interface AbyssTier {
    tier: string
    name: string
    /** The hull that runs it; null when the tier isn't worth running. */
    ship_id: number | null
    who: string
    isk: string
    start?: boolean
}

export interface AbyssWeather {
    name: string
    lose: string
    gain: string
    fly: string
    on?: boolean
}

export const abyss_filaments = {
    words: [
        { word: 'Calm', head: 'Tier', text: 'How hard. Calm is T1' },
        { word: 'Dark', head: 'Weather', text: 'What the space does to your ship' },
    ],
    note: 'Every filament name has two parts. Buy the tier you can survive and the weather your ship likes.',
    tiers: [
        { tier: 'T0', name: 'Tranquil', ship_id: 602, who: 'Kestrel, solo', isk: '13M', start: true },
        { tier: 'T1', name: 'Calm', ship_id: 17619, who: 'Hookbill, solo', isk: '28M' },
        { tier: 'T2', name: 'Agitated', ship_id: 11379, who: 'Hawk, solo', isk: '77M' },
        { tier: 'T3', name: 'Fierce', ship_id: null, who: 'Run solo T2 instead', isk: '—' },
        { tier: 'T4', name: 'Raging', ship_id: 11379, who: '3 Hawks', isk: '114M' },
        { tier: 'T5', name: 'Chaotic', ship_id: 11393, who: 'Retribution trio', isk: '191M' },
        { tier: 'T6', name: 'Cataclysmic', ship_id: 17715, who: 'Gila, solo', isk: '380–400M' },
    ] satisfies AbyssTier[],
    start_here: 'Start here',
    scale: { easier: 'Easier', label: 'ISK an hour, per pilot', harder: 'Harder' },
    climb: 'Climb one tier at a time. Stay at T4 or below until your support skills are at V.',
    climb_button: 'Check my skills',
    climb_href: '/account/#training',
    weather_label: 'The weather: fly the one your ship likes',
    labels: { lose: 'Lose', gain: 'Gain', fly: 'Fly' },
    weather: [
        { name: 'Dark', lose: 'Turret range', gain: '+50% speed', fly: 'Kestrel, Hookbill, Hawk', on: true },
        { name: 'Firestorm', lose: 'Thermal resist', gain: '+50% armor HP', fly: 'Retribution and Deacon' },
        { name: 'Gamma', lose: 'Explosive resist', gain: '+50% shield HP', fly: 'Gila, Ishtar' },
        { name: 'Exotic', lose: 'Kinetic resist', gain: '+50% scan resolution', fly: 'Gila' },
        { name: 'Electrical', lose: 'EM resist', gain: 'Faster capacitor', fly: 'Stormbringer' },
    ] satisfies AbyssWeather[],
}

// ---------------------------------------------------------------- ships

export interface AbyssShip {
    ship_ids: number[]
    level: string
    name: string
    site: string
    alpha?: boolean
    cost: string
    per_hour: string
    note: string
    /** A fit in our fitting library for this card; left out when there is none. */
    fit?: { fitting_id: number; fitting_name: string }
}

export const abyss_ships = {
    labels: { costs: 'Costs', per_hour: 'An hour', alpha: 'Alpha' },
    ships: [
        { ship_ids: [602], level: 'Start', name: 'Kestrel', site: 'T0 Dark · solo', alpha: true, cost: '4–8M', per_hour: '13M', note: 'Learning runs. Lose a few and learn the rooms.' },
        { ship_ids: [17619], level: 'Next', name: 'Navy Hookbill', site: 'T1 Dark · solo', alpha: true, cost: '17–28M', per_hour: '28M', note: '99.6% of runs survive. 10 minutes a run.' },
        { ship_ids: [11379], level: 'Then', name: 'Hawk', site: 'T2 Dark solo, T4 in threes', cost: '40–55M', per_hour: '77–117M', note: 'Solo in T2, then T3 and T4 with two friends.' },
        { ship_ids: [11393, 37457], level: 'Group', name: 'Retribution + Deacon', site: 'T5 Firestorm · trio', cost: '55M each', per_hour: '191M', note: 'Two Retributions and a Deacon. 99.2% survive.' },
        {
            ship_ids: [17715, 12005],
            level: 'Top',
            name: 'Gila or Ishtar',
            site: 'T5–T6 · solo',
            cost: '0.8–1.5B',
            per_hour: '380–400M',
            note: '15-minute runs. 99.4% survive.',
            fit: { fitting_id: 354, fitting_name: '[FL33T] PVE Ishtar' },
        },
    ] satisfies AbyssShip[],
    video: { youtube_id: '1ygn3T9mTlY', lead: 'Before your first Hookbill run, watch', title: 'The Definitive Hookbill', channel: 'Rixx Javix', length: '9:06', age: '2 months ago' },
    guides: [
        { slug: 'abyssals', ship_id: 602, label: 'Abyss guide' },
        { slug: 'abyss-trio-hawk-t5-dark', ship_id: 11379, label: 'Hawk trio guide' },
        { slug: 'abyss-nergal-trio-t6-firestorm', ship_id: 11393, label: 'Retribution trio guide' },
    ],
}

export const ship_render = render

// ---------------------------------------------------------------- rooms

export const abyss_rooms = {
    pay: { value: '28–77M', text: 'an hour, solo: Hookbill in T1 to Hawk in T2' },
    steps: [
        { title: 'Reload', text: 'Ammo and cap booster, before you take the gate.' },
        { title: 'Turn and burn', text: 'Turn 180° and burn away while the room loads.' },
        { title: 'Kite and kill', text: 'Keep your range, move sideways, follow the kill order.' },
        { title: 'Loot and go', text: 'Take the main cache, then the gate. Skip the extras if behind.' },
    ],
    clock: { start: '20:00', rooms: ['Room 1', 'Room 2', 'Room 3'], lost: 'Ship and pod lost at', end: '0:00' },
    order_label: 'Kill order in every room',
    order: [
        { title: 'Webs and scrams', text: 'They slow you' },
        { title: 'Neuts', text: 'They drain your capacitor' },
        { title: 'Damage', text: 'Whatever hits hardest' },
        { title: 'Big ships', text: 'Last' },
    ],
    sheet_label: 'When the room is one of these',
    sheet: [
        { room: 'Tessella', kill: 'Snarecasters, then Fogcasters', tip: 'Fast. Kite them as long as you can.' },
        { room: 'Overmind', kill: 'Snarecaster, Starving, Spotlighter, Overmind', tip: 'Stay outside 15 km. Slow room.' },
        { room: 'Triglavian', kill: 'Starving, Tangling, Ghosting, then Damaviks', tip: 'Burn away to reset their guns.' },
        { room: 'Leshak', kill: 'Starving, then Blinding and Renewing', tip: 'They hold 12 to 65 km.' },
        { room: 'Sleepers', kill: 'Webs, then neuts', tip: 'Keep moving sideways.' },
        { room: 'Karybdis', kill: 'Neuts, webs, then Karybdis', tip: 'She can one-shot you. Slow room.' },
        { room: 'Deepwatcher', kill: 'The Deepwatchers', tip: 'Never stop moving. Slow room.' },
        { room: 'Marshal', kill: 'Arrester, Drainer, then Marker', tip: 'Clear Attack Pacifiers first.' },
        { room: 'Sansha', kill: 'Heralds', tip: 'Ignore Priests unless there are four.' },
        { room: 'Angels', kill: 'Lucifer Cynabals', tip: 'Overheat everything. Expect a loss.' },
    ],
    donts: [
        { bold: 'Don\'t fly into blue or white clouds', rest: 'in a frigate.' },
        { bold: 'Don\'t loot every node in a slow room.', rest: 'The clock kills more pilots than the rats.' },
    ],
}

// ---------------------------------------------------------------- group

export interface AbyssGroupRow {
    name: string
    sub: string
    pilots: number
    /** Millions an hour, each. */
    value: number
    best?: boolean
}

export const abyss_group = {
    max: 191,
    alone: {
        label: 'T0 to T3',
        title: 'Run alone',
        rows: [
            { name: 'Hookbill, T1 Dark', sub: 'solo', pilots: 1, value: 28, best: true },
            { name: '3 Hookbills, T2 Dark', sub: 'each', pilots: 3, value: 21 },
            { name: 'Hawk, T2 Dark', sub: 'solo', pilots: 1, value: 77, best: true },
            { name: '3 Hawks, T3 Dark', sub: 'each', pilots: 3, value: 60 },
        ] satisfies AbyssGroupRow[],
        note: 'Three pilots split one cache per room but clear it only 1.5 to 2 times faster.',
    },
    together: {
        label: 'From T4',
        title: 'Group up',
        rows: [
            { name: '3 Hawks, T4 Dark', sub: 'each', pilots: 3, value: 114, best: true },
            { name: 'Retribution trio, T5 Firestorm', sub: 'each', pilots: 3, value: 191, best: true },
        ] satisfies AbyssGroupRow[],
        note: 'The sites get hard enough that three ships clear them much faster than one.',
    },
    sizes_label: 'Pilots a site takes',
    sizes: [
        { name: 'Frigate site', pilots: 3 },
        { name: 'Destroyer site', pilots: 2 },
        { name: 'Cruiser site', pilots: 1 },
    ],
}

// ---------------------------------------------------------------- alts

export const abyss_alts = {
    rows: [
        { accounts: 1, label: 'One account', sub: 'Hawk, T2 Dark', lo: 77, hi: 77, text: '77M' },
        { accounts: 3, label: 'Three Hawks', sub: 'T3 Dark, all yours', lo: 180, hi: 180, text: '180M' },
        { accounts: 3, label: 'Three Hawks', sub: 'T4 Dark, all yours', lo: 342, hi: 342, text: '342M', on: true },
        { accounts: 3, label: 'Retribution trio', sub: 'T5 Firestorm, all yours', lo: 573, hi: 573, text: '573M' },
    ] satisfies IskAltsRow[],
    max: 600,
    cost: {
        account_value: '1,110M',
        account_sub: 'a month: 225 PLEX, when you buy a year of Omega on sale',
        head: 'Pays for both alts after',
        value: '~6.5 hours',
        sub: 'of three Hawks in T4 a month.',
    } satisfies IskAltsCost,
    rules: [
        { title: 'Box a tier you already clear', text: 'When the clock runs out you lose three ships and three pods, not one.' },
        { title: 'Omega on every account', text: 'An alpha account can\'t log in while another account is running. Alphas also miss many hulls and T2 modules.', link: { href: 'https://wiki.eveuniversity.org/Clone_states', label: 'What alphas can\'t do' } },
        { title: 'Don\'t broadcast inputs', text: 'One keypress must reach one window. CCP bans tools that copy it to several.', no: true },
    ] satisfies IskAltsRule[],
}

// ---------------------------------------------------------------- math

export const abyss_math = {
    rest_label: 'Running pays the rest',
    rest_note: '<1 hour of three-Hawk T4',
    pay_rows: [
        { label: 'Without farming', lo: 6.5, hi: 6.5, text: '~6.5 h' },
        { label: 'With farming', lo: 1.6, hi: 1.6, text: '~1.6 h', on: true },
    ] satisfies IskMathRow[],
    pay_max: 10,
    rev_rows: [
        { label: 'One account', lo: 49, hi: 49, text: '~49 h' },
        { label: 'Three accounts', lo: 6.5, hi: 11, text: '6.5–11 h', on: true },
    ] satisfies IskMathRow[],
    rev_max: 55,
    rev_label: 'After that, a 3.75B fitted dread',
    rev_title: 'Hours to buy a Revelation',
    call_head: 'Box the alts, yolo the dreads',
    call_text: 'That’s Minmatar Fleet. Train your alts free as alphas to 5M SP, let them pay for themselves, and a lost Revelation costs about 11 hours in three Hawks, not a month.',
}

// ---------------------------------------------------------------- safety

export type AbyssSecCell = 'ok' | 'sus' | 'no'

const SEC_LIMIT: Record<string, number> = { '0.8': 3, '0.7': 4, '0.6': 5, '0.5': 6 }

function sec_cell(sec: string, tier: number): AbyssSecCell {
    if (sec === '1.0' || sec === '0.9')
        return 'no'
    return tier <= SEC_LIMIT[sec] ? 'ok' : 'sus'
}

const SECS = ['1.0', '0.9', '0.8', '0.7', '0.6', '0.5']
const TIERS = [0, 1, 2, 3, 4, 5, 6]

export const abyss_safety = {
    steps: [
        { title: 'Make a deep safe', text: 'Be inside a site at downtime. The server puts you somewhere random in space. Bookmark it.' },
        { title: 'Open filaments there', text: 'Never on a gate or an undock. You come back out where you went in.' },
        {
            title: 'Pick a large, quiet system',
            text: 'Ask in the abyss channel on Discord for current ones, or read',
            link: { text: 'where to run Abyss', href: 'https://wiki.eveuniversity.org/Where_to_run_Abyss' },
            after: '.',
        },
        { title: 'Drop the loot after every run', text: 'Into a cloaked hauler nearby, or a station.' },
        { title: 'Fly a clone you can lose', text: 'The clock takes your pod too. You wake up in your home station with your skills, but the implants are gone. Insure T1 hulls when you buy them.' },
    ] as { title: string; text: string; link?: { text: string; href: string }; after?: string }[],
    dont: { bold: 'Don\'t start a run with the last run\'s loot in your hold.', rest: 'One loss wipes out the evening.' },
    grid_label: 'Where each tier opens',
    tiers: TIERS.map((tier) => `T${tier}`),
    grid: SECS.map((sec) => ({ sec, cells: TIERS.map((tier) => sec_cell(sec, tier)) })),
    key: [
        { cell: 'ok' as AbyssSecCell, text: 'Opens' },
        { cell: 'sus' as AbyssSecCell, text: 'Suspect when you come out' },
        { cell: 'no' as AbyssSecCell, text: 'Won\'t open' },
    ],
    note: 'Security 0.5 and lower: every tier opens. A suspect can be shot by anyone without CONCORD stepping in.',
    note_link: { text: 'CCP\'s rules', href: 'https://www.eveonline.com/news/view/changes-to-security-status-and-abyssal-filaments' },
}

// ---------------------------------------------------------------- deeper

export const abyss_deeper = {
    videos: [
        { youtube_id: 'No_AE4bHrkE', title: 'Running Abyssals: don\'t know how? Start here', channel: 'Gildii Auscent', length: '12:34', age: '8 months ago' },
        { youtube_id: '1ygn3T9mTlY', title: 'The Definitive Hookbill', channel: 'Rixx Javix', length: '9:06', age: '2 months ago' },
        { youtube_id: 't4q7tOItHRo', title: 'Multibox frigate abyssals: two Retributions and a Deacon', channel: 'Gustav Mannfred', length: '8:52', age: '1 year ago' },
        { youtube_id: '1ng0sPhf_4g', title: 'Gila in T5 Exotics', channel: 'Bombeldo The Wizard', length: '18:19', age: '5 months ago' },
    ] satisfies IskVideo[],
    reads: [
        { image: '/images/guides-cover.jpg', kind: 'Our guide', title: 'The ISK Ladder', text: 'Abyssals next to every other way to make ISK.', href: '/learning/guides/isk-ladder/' },
        { image: render(17715), kind: 'abysstracker.com', title: 'Abyss fits and run data', text: 'Fits for every hull and tier, with logged ISK an hour.', href: 'https://abysstracker.com' },
        { image: '/images/fitting-cover-wormhole.jpg', kind: 'EVE University wiki', title: 'Abyssal Deadspace', text: 'Every room, rat and cloud explained.', href: 'https://wiki.eveuniversity.org/Abyssal_Deadspace' },
        { image: render(602), kind: 'EVE University wiki', title: 'Abyssal Community Fits', text: 'The standard Kestrel fit for your first runs.', href: 'https://wiki.eveuniversity.org/Abyssal_Community_Fits' },
    ] satisfies IskRead[],
}
