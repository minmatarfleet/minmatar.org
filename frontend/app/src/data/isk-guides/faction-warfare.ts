/**
 * The Faction Warfare ISK guide's English content
 * (/learning/guides/faction-warfare-isk-guide/). The section components under
 * components/blocks/isk-guide/faction-warfare/ render it.
 */
import type { IskSectionRef } from '@/data/isk-guides'
import { get_type_render } from '@helpers/eve_image'
import type { IskHeroStat } from '@components/blocks/isk-guide/IskHero.astro'
import type { IskAltsRow } from '@components/blocks/isk-guide/IskAlts.astro'
import type { IskMathRow } from '@components/blocks/isk-guide/IskMath.astro'
import type { IskRead, IskVideo } from '@components/blocks/isk-guide/IskDeeper.astro'

export const fw_sections: IskSectionRef[] = [
    { id: 'loop', title: 'How the money works' },
    { id: 'sites', title: 'Which plexes to run' },
    { id: 'ships', title: 'Ships to fly' },
    { id: 'friends', title: 'Plexing with friends' },
    { id: 'alts', title: 'One player, three accounts' },
    { id: 'math', title: 'Make your alts pay for themselves' },
    { id: 'sell', title: 'Sell your LP to the alliance' },
    { id: 'deeper', title: 'Go deeper' },
]

export const fw_hero = {
    lede: 'Faction Warfare is the most accessible ISK generation method, allowing you to generate nullsec-level income with a 5 million ISK destroyer. Learn how to scale to billions of ISK per day.',
    stats: [
        { icon: '/images/icons/48px-Doctrines.png', label: 'Solo', value: '~47M', note: 'alpha account, T1 destroyer' },
        { icon: '/images/icons/48px-Fleet.png', label: 'With friends', value: '110–330M', note: 'omega account, cruisers' },
        { icon: '/images/icons/64px-Wallet.png', label: 'Three accounts', value: '300M+', note: 'multi-boxers, with practice' },
    ] satisfies IskHeroStat[],
}

export interface FwLoopStep {
    step: string
    /** 'icon' shows the image, 'timer' the 10-minute ring, 'lp' the LP badge. */
    visual: 'icon' | 'timer' | 'lp'
    icon?: string
    value: string
    text: string
}

export const fw_loop = {
    kicker: 'The loop',
    title: 'How the money works',
    sub: 'Repeat these four steps. The rest of the guide helps you do each one faster and safer.',
    steps: [
        { step: '1 · Fly to the frontline', visual: 'icon', icon: '/images/icons/64px-Sovereignty.png', value: 'Frontline', text: 'The systems where the war is fought. They pay the most LP.' },
        { step: '2 · Hold a plex', visual: 'timer', value: '10 min', text: 'Stay inside its capture ring until the timer ends.' },
        { step: '3 · Get LP', visual: 'lp', value: '22,500 LP', text: 'Paid as soon as the timer ends.' },
        { step: '4 · Sell the LP', visual: 'icon', icon: '/images/icons/64px-Wallet.png', value: '15.8M ISK', text: 'Our loyalty desk buys it at 700 ISK each.' },
    ] satisfies FwLoopStep[],
    total: [
        { label: 'Per plex', value: '15.8M' },
        { label: 'Plexes an hour', value: '~3' },
        { label: 'An hour', value: '~47M' },
    ],
    total_note: 'A plex takes 10 minutes. Travel, scanning and waiting at the gate fill the rest of the hour.',
    enlist_head: 'Enlist first.',
    enlist_text: 'At any Minmatar Republic station, open the Militia Office and join the Tribal Liberation Force. You need 0.0 or better standing with the Republic. From then on the Amarr militia can shoot you anywhere, highsec included.',
    enlist_link: { label: 'How enlisting works', href: 'https://wiki.eveuniversity.org/Factional_Warfare' },
    video: {
        lead: 'New to FW? Watch first',
        youtube_id: 'tKVJnJalzyk',
        title: 'Faction Warfare Guide 2026',
        channel: 'Down the Chain',
        length: '17:07',
        age: '3 months ago',
    },
}

export interface FwSite {
    name: string
    ship: string
    paid: number
    lp: string
    /** Millions an hour; hi > lo draws a lighter range. */
    lo: number
    hi: number
    isk: string
    start?: boolean
}

export const fw_sites = {
    kicker: 'Pick a plex',
    title: 'Which plexes to run',
    sub: 'These four pay the best. Skip the others unless you want a fight.',
    decode: [
        { word: 'Small', label: 'Size', text: 'Destroyers and smaller' },
        { word: 'NVY', label: 'Hulls', text: 'Tech I and Navy only' },
        { word: '1', label: 'Paid in full', text: 'One pilot. Two split it' },
    ],
    decode_note: 'The name tells you which ships the gate allows and how many pilots get paid. ELTs are different: up to five pilots in any destroyer.',
    head: { plex: 'Plex', ship: 'Ship', paid: 'Paid in full', lp: 'LP each', isk: 'ISK an hour' },
    max: 110,
    rows: [
        { name: 'Small NVY-1', ship: 'Thrasher', paid: 1, lp: '22,500', lo: 47, hi: 47, isk: '~47M', start: true },
        { name: 'Small ADV-1', ship: 'Thrasher Fleet Issue', paid: 1, lp: '26,250', lo: 55, hi: 55, isk: '~55M' },
        { name: 'ELT-5', ship: 'Any destroyer', paid: 5, lp: '45,000', lo: 63, hi: 95, isk: '63–95M' },
        { name: 'Moderate NVY-3', ship: 'Exequror Navy Issue', paid: 3, lp: '52,500', lo: 92, hi: 110, isk: '92–110M' },
    ] satisfies FwSite[],
    start_here: 'Start here',
}

export interface FwShip {
    type_id: number
    level: string
    name: string
    class_name: string
    alpha: boolean
    cost: string
    isk: string
    /** Plex names are bold: [text, bold?] pairs. */
    runs: [string, boolean][]
    fit?: { fitting_id: number; fitting_name: string }
}

export const fw_ships = {
    kicker: 'Ships',
    title: 'Ships to fly',
    sub: 'Start in a cheap ship. You will lose some.',
    labels: { cost: 'Costs', isk: 'ISK an hour', runs: 'Runs', alpha: 'Alpha', omega: 'Omega' },
    ships: [
        {
            type_id: 16242, level: 'Start', name: 'Thrasher', class_name: 'Destroyer', alpha: true, cost: '5M', isk: '~47M',
            runs: [['Small NVY-1', true], [', solo.', false]],
            fit: { fitting_id: 392, fitting_name: '[NVY] Shield AC Thrasher' },
        },
        {
            type_id: 73794, level: 'Next', name: 'Thrasher Fleet Issue', class_name: 'Navy destroyer', alpha: true, cost: '20–40M', isk: '55–95M',
            runs: [['Small ADV-1', true], [' solo, or an ', false], ['ELT', true], [' with friends.', false]],
            fit: { fitting_id: 375, fitting_name: '[NVY] AC Thrasher Fleet Issue' },
        },
        {
            type_id: 29344, level: 'Then', name: 'Exequror Navy Issue', class_name: 'Navy cruiser', alpha: false, cost: '80M', isk: '92–110M',
            runs: [['Moderate NVY-3', true], [' with two friends.', false]],
            fit: { fitting_id: 77, fitting_name: '[NVY] Blaster Exequror Navy Issue' },
        },
    ] satisfies FwShip[],
    note: 'Move up when you can afford to lose your current ship. Alpha accounts can fly the Thrasher Fleet Issue hull too: navy ships up to battleship size are allowed. The fits use T2 guns, which need Omega skills, so on an alpha fit the best meta version of each T2 module.',
    note_link: { label: 'What alphas can fly', href: 'https://wiki.eveuniversity.org/Clone_states' },
    guides: [
        { label: 'Frigate guide', slug: 'navy-frigate-guide', type_id: 17812 },
        { label: 'Destroyer guide', slug: 'navy-destroyer-metagame', type_id: 73794 },
        { label: 'Cruiser guide', slug: 'faction-warfare-cruiser-guide', type_id: 29344 },
    ],
}

export const fw_friends = {
    kicker: 'With friends',
    title: 'Plexing with friends',
    sub: 'Split up and run two or three Moderates at once. Each pilot holds one, and everyone gets paid for all of them.',
    lanes: ['Moderate A', 'Moderate B', 'Moderate C'],
    axis_start: 'Start',
    axis_end: 'One hour',
    one: {
        label: 'Three pilots, one plex at a time',
        title: 'Three captures',
        value: '~110M',
        per: 'an hour, each',
        verdict: 'All three sit through every timer.',
    },
    parallel: {
        label: 'Three pilots, three plexes at once',
        title: 'Up to nine',
        value: '220–330M',
        per: 'an hour, each',
        verdict: 'Each pilot holds a plex. Everyone joins for the last minute, so all three get paid for each capture.',
    },
    key_hold: 'One pilot holds it',
    key_last: 'Everyone inside for the last minute',
    cards: [
        {
            image: '/images/guides/faction-warfare-battlefields-map.png',
            label: 'Fleet site · 30 pilots',
            title: 'Battlefields',
            pay: '150,000 LP',
            points: [
                'Join these fleets in the militia Discord and listen to the fleet commander.',
                'Bring at least a navy cruiser, ideally a battleship.',
                'Stay in the site and follow orders to get the full payout.',
            ],
        },
        {
            image: '/images/guides/guides/level5s/wrath_of_angels.png',
            label: 'Pirate invasion · any size',
            title: 'Insurgencies',
            pay: '1.5M LP',
            points: [
                'Run ADV plexes in the invaded systems.',
                'Your share of the work must reach 45% for full pay.',
                'A lost insurgency still pays 40%.',
            ],
        },
    ],
    up_to: 'up to',
    each: 'each',
}

export const fw_alts = {
    kicker: 'Scale with alts',
    title: 'One player, three accounts',
    sub: "Here's how Faction Warfare scales with multiple accounts.",
    max: 500,
    rows: [
        { accounts: 1, label: 'Small NVY-1', sub: 'One Thrasher', lo: 47, hi: 47, text: '~47M' },
        { accounts: 3, label: 'Moderate NVY-3', sub: 'Three Exequror Navy Issues', lo: 276, hi: 330, text: '276–330M', on: true },
        { accounts: 5, label: 'ELT', sub: 'Five Farm Algos', lo: 315, hi: 475, text: '315–475M' },
    ] satisfies IskAltsRow[],
}

export const fw_math = {
    kicker: 'The math',
    title: 'Make your alts pay for themselves',
    sub: 'Multi-boxing is a system that saves you time. It’s not a second job. Run your accounts this way and you expand your income almost for free: less time farming, more time on grid.',
    rest_label: 'Plexing pays the rest',
    rest_note: '<1 hour of Moderates',
    rev_rows: [
        { label: 'One account', lo: 80, hi: 80, text: '~80 h', outcome: 'Nearly a month of mindless grinding' },
        { label: 'Three accounts', lo: 11.4, hi: 13.6, text: '11–14 h', on: true, outcome: 'A few nights of running complexes and fighting players' },
    ] satisfies IskMathRow[],
    rev_max: 85,
    rev_label: 'A Revelation dreadnought, 3.75B fitted, paid for by plexing',
    rev_title: 'Hours to fund a Revelation',
    call_head: 'Farm smarter, not harder',
    call_text: 'This is Minmatar Fleet. We want our players undocked and destroying ships as much as possible, not locked away farming for hours. The faster you can make ISK casually, the faster you can feed dreadnoughts.',
}

export const fw_sell = {
    kicker: 'Sell LP',
    title: 'Sell your LP to the alliance',
    sub: 'Use the loyalty buyback until your first billion ISK. After building sufficient capital, consider converting your own loyalty points for deeper profits.',
    how_much: 'How much LP?',
    lp_note: 'Tribal Liberation Force LP',
    lp_min: 100_000,
    lp_max: 2_500_000,
    lp_step: 100_000,
    lp_start: 500_000,
    ticks: ['100k', '1.25M', '2.5M'],
    standard: { label: 'Standard', badge: 'Most pilots', note: 'Paid when a converter picks up your order.' },
    express: { label: 'Express', note: 'Paid within 24 hours. Use it when you need ISK fast.' },
    isk_each: 'ISK each',
    flow: [
        { title: 'Post a sell order', text: 'On the loyalty desk, in steps of 100,000 LP, up to 2.5M per order.' },
        { title: 'A converter claims it', text: 'You get a Discord thread naming who to send the LP to.' },
        { title: 'Send the LP, get paid', text: 'Transfer it in game. The ISK lands in your wallet.' },
    ],
    next_text: 'Past your first billion and ready to convert LP yourself?',
    next_button: 'Loyalty points guide',
    next_slug: 'selling-loyalty-points',
}

export const fw_deeper = {
    kicker: 'Reference',
    title: 'Go deeper',
    sub: 'Videos for the basics, then every detail.',
    videos: [
        { youtube_id: 'tKVJnJalzyk', title: 'Faction Warfare Guide 2026', channel: 'Down the Chain', length: '17:07', age: '3 months ago' },
        { youtube_id: 'RHCUqcqMlD4', title: 'The best Faction Warfare starting guide', channel: 'Loru Gaming', length: '10:31', age: '4 months ago' },
        { youtube_id: 'e0iFrp30GEk', title: 'Factional Warfare basics', channel: 'Gildii Auscent', length: '14:10', age: '1 year ago' },
        { youtube_id: 'PCJZiumhbpA', title: '650 DPS Thrasher Fleet Issue in FW', channel: 'Gustav Mannfred', length: '21:27', age: '5 months ago' },
    ] satisfies IskVideo[],
    reads: [
        { image: '/images/guides/seo/faction-warfare-plexing.png', kind: 'Our guide', title: 'Faction Warfare Complexes', text: 'LP and victory points for every plex, and the full landing rules.', href: '/learning/guides/faction-warfare-plexing/' },
        { image: '/images/guides/faction-warfare-battlefields-grid.png', kind: 'Our guide', title: 'Battlefields', text: 'Grid layout, point running, ships and conduct.', href: '/learning/guides/faction-warfare-battlefields/' },
        { image: '/images/guides/seo/faction-warfare-advantage.png', kind: 'Our guide', title: 'Advantage sites', text: 'Rendezvous points, outposts and depots, with fits.', href: '/learning/guides/faction-warfare-advantage/' },
        { image: '/images/guides/wiki_frontlines.png', kind: 'EVE University wiki', title: 'Faction warfare', text: 'How faction warfare works, from enlisting to taking systems.', href: 'https://wiki.eveuniversity.org/Factional_Warfare' },
        { image: '/images/warzone-cover.jpg', kind: 'CCP Games', title: 'Cradle of War notes', text: 'The current sites and battlefield rewards.', href: 'https://www.eveonline.com/news/view/cradle-of-war-expansion-notes' },
        { image: get_type_render(16242, 128), kind: 'EVE University wiki', title: 'Alpha clones', text: 'What a free account can fly and train.', href: 'https://wiki.eveuniversity.org/Clone_states' },
    ] satisfies IskRead[],
}
