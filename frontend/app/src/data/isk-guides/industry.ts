/**
 * The Industry ISK guide's English content: every figure and line the
 * section components under components/blocks/isk-guide/industry/ render.
 * Prices are October 2026 Amamake averages; the Hurricane bill of materials
 * is the SDE's (blueprint 24703).
 */
import type { IskSectionRef } from '@/data/isk-guides'
import { get_bpc_icon, get_type_icon, get_type_render } from '@helpers/eve_image'

export const industry_sections: IskSectionRef[] = [
    { id: 'loop', title: 'How the money works' },
    { id: 'pick', title: 'Build what dies' },
    { id: 'path', title: 'Four hulls to climb' },
    { id: 'skills', title: 'Skills to build' },
    { id: 'blueprints', title: 'Research materials first' },
    { id: 'math', title: 'What a Hurricane costs' },
    { id: 'where', title: 'Build in Amamake, buy in Jita' },
    { id: 'lp', title: 'Build with your LP' },
    { id: 'reactions', title: '11 more slots per character' },
    { id: 'tracker', title: 'Reactions tracker' },
    { id: 'orders', title: 'Build for the alliance' },
    { id: 'alts', title: 'One player, three builders' },
    { id: 'deeper', title: 'Go deeper' },
]

export const type_icon = (type_id: number) => get_type_icon(type_id, 64)
export const type_render = (type_id: number) => get_type_render(type_id, 512)
export const type_blueprint = (type_id: number, copy = false) => get_bpc_icon(type_id, copy, 64)

export const HURRICANE = 24702
export const HURRICANE_BLUEPRINT = 24703

export const industry_hero = {
    lede: 'Build the ships the warzone loses, in our own structures, and sell them in Amamake or to the alliance. One builder runs 11 jobs while you fleet, and two more characters on the same account triple that.',
    stats: [
        { icon: '/images/icons/48px-Doctrines.png', label: 'Solo', value: '~820', note: 'ISK per LP, building navy hulls' },
        { icon: '/images/icons/48px-Fleet.png', label: 'With friends', value: '57M', note: 'a Hurricane on alliance order' },
        { icon: '/images/icons/64px-Wallet.png', label: 'Three builders', value: '33 jobs', note: 'one account, all running at once' },
    ],
}

// ---------------------------------------------------------------- the loop

export interface IndustryLoopNode {
    step: string
    icon: string
    value: string
    text: string
}

export const industry_loop = {
    nodes: [
        { step: '1 · Pick a hull', icon: '/images/icons/48px-Market.png', value: '1,569 lost', text: 'Rifters lost in the warzone in October. Only 909 sold in Amamake.' },
        { step: '2 · Buy materials', icon: '/images/icons/48px-Marketdeliveries.png', value: 'Jita', text: 'Alliance freight brings them to Amamake at 450 ISK/m³.' },
        { step: '3 · Build', icon: type_blueprint(HURRICANE_BLUEPRINT), value: 'Amamake', text: 'Run the job in our Sotiyo with a researched blueprint.' },
        { step: '4 · Sell or deliver', icon: '/images/icons/48px-Contractsicon.png', value: '57M', text: 'What the alliance order pays for one Hurricane.' },
    ] as IndustryLoopNode[],
    total: [
        { label: 'The order pays', value: '57M' },
        { label: 'Materials, fees and freight', value: '~51M' },
        { label: 'You keep, per Hurricane', value: '~6M' },
    ],
}

// ---------------------------------------------------------------- what to build

export const industry_pick = {
    lost_title: 'Lost faster than sold',
    key_sold: 'Sold in Amamake',
    key_lost: 'Lost in the warzone',
    key_month: 'October 2026',
    bar_max: 1600,
    hulls: [
        { type_id: 587, name: 'Rifter', class: 'Frigate', sold: 909, lost: 1569 },
        { type_id: 16242, name: 'Thrasher', class: 'Destroyer', sold: 437, lost: 860 },
        { type_id: 73794, name: 'Thrasher Fleet Issue', class: 'Navy destroyer', sold: 585, lost: 1083 },
    ],
    price_title: 'Price above Jita',
    price_key: 'What sells in Amamake, by type',
    cat_max: 32,
    cats: [
        { name: 'Rigs', sold: '109B sold', pct: 32, on: true },
        { name: 'Ships', sold: '440B sold', pct: 20, on: true },
        { name: 'Modules', sold: '329B sold', pct: 17, on: false },
        { name: 'Ammo', sold: '78B sold', pct: 9, on: false },
    ],
    price_note: 'Ships and rigs leave the most margin. Ammo sells by the million but barely above Jita, so use it to learn the industry window.',
    next: 'Every month the report lists what sold, what died, and what still pays after freight.',
    next_button: 'Amamake Market Report',
}

// ---------------------------------------------------------------- solo path

export type IndustryPlanKey = 'thrasher' | 'navy' | 'reactions'

export interface IndustryRung {
    type_id: number
    level: string
    name: string
    class: string
    sells: string
    sells_note: string
    profit: string
    profit_note: string
    text: string
    plan: IndustryPlanKey
}

export const industry_path = {
    sells_label: 'Sells for',
    profit_label: 'Profit',
    blueprint_button: 'View blueprint',
    skills_button: 'View skill plan',
    rungs: [
        { type_id: 16242, level: 'Start', name: 'Thrasher', class: 'Destroyer', sells: '~1M', sells_note: 'in Jita', profit: 'Practice', profit_note: 'learn the loop', text: '437 sold in Amamake in October. Your first blueprint.', plan: 'thrasher' },
        { type_id: 73794, level: 'Next', name: 'Thrasher Fleet Issue', class: 'Navy destroyer', sells: '16.7M', sells_note: 'Amamake average', profit: '~820', profit_note: 'ISK per LP', text: '585 sold. Built from your own LP, it beats the desk.', plan: 'navy' },
        { type_id: 29344, level: 'Then', name: 'Exequror Navy Issue', class: 'Navy cruiser', sells: '~49M', sells_note: 'Amamake average', profit: '+20%', profit_note: 'above Jita', text: '193 sold. The Moderate plexing hull.', plan: 'navy' },
        { type_id: 33157, level: 'Later', name: 'Hurricane Fleet Issue', class: 'Navy battlecruiser', sells: '~114M', sells_note: 'Amamake average', profit: '+7%', profit_note: 'above Jita', text: '57 sold. Fewer buyers, so build a few at a time.', plan: 'navy' },
    ] as IndustryRung[],
    next: 'Move up when the last build sold without help.',
    guides: [
        { guide_slug: 'navy-destroyer-metagame', type_id: 73794, label: 'Destroyer guide' },
        { guide_slug: 'faction-warfare-cruiser-guide', type_id: 29344, label: 'Cruiser guide' },
    ],
    supply_chain: 'Supply chain',
}

// ---------------------------------------------------------------- skill plans

export interface IndustryPlanSkill {
    name: string
    level: number
    group: 'build' | 'slots' | 'sell' | 'research' | 'prerequisite'
}

export interface IndustryPlanTier {
    days_line: string
    skills: IndustryPlanSkill[]
    /** One "Skill Name IV" line per level, prerequisites first: EVE's skill queue pastes this. */
    eve_text: string
}

export interface IndustryPlan {
    key: IndustryPlanKey
    name: string
    type_id: number
    /** Item icon instead of a ship render. */
    icon?: boolean
    note: string
    days_to_start: number
    /** Heading for the "build" group, when it isn't "Build it". */
    build_label?: string
    basic: IndustryPlanTier
    advanced: IndustryPlanTier
}

export const SKILL_GROUP_LABELS: Record<IndustryPlanSkill['group'], string> = {
    build: 'Build it',
    slots: 'Job slots',
    sell: 'Sell it',
    research: 'Research',
    prerequisite: 'Prerequisites',
}

// Ranks and prerequisites from ESI dogma. Times: a new character at 1,800 SP an hour.
export const industry_skills = {
    plan_title: '{name}: skill plan',
    check_skills: 'Check my skills',
    basic: 'Basic',
    advanced: 'Advanced',
    copy: 'Copy to EVE',
    plans: [
        {
            key: 'thrasher',
            name: 'Thrasher build',
            type_id: 16242,
            note: 'Your own blueprint, researched',
            days_to_start: 4,
            basic: {
                days_line: '4 days from a new character',
                skills: [
                    { name: 'Industry', level: 3, group: 'build' },
                    { name: 'Mass Production', level: 4, group: 'slots' },
                    { name: 'Accounting', level: 3, group: 'sell' },
                    { name: 'Trade', level: 4, group: 'prerequisite' },
                ],
                eve_text: ['Industry I', 'Industry II', 'Industry III', 'Mass Production I', 'Mass Production II', 'Mass Production III', 'Mass Production IV', 'Trade I', 'Trade II', 'Trade III', 'Trade IV', 'Accounting I', 'Accounting II', 'Accounting III'].join('\n'),
            },
            advanced: {
                days_line: '92 more days after Basic',
                skills: [
                    { name: 'Industry', level: 5, group: 'build' },
                    { name: 'Advanced Industry', level: 5, group: 'build' },
                    { name: 'Mass Production', level: 5, group: 'slots' },
                    { name: 'Advanced Mass Production', level: 5, group: 'slots' },
                    { name: 'Accounting', level: 4, group: 'sell' },
                    { name: 'Broker Relations', level: 4, group: 'sell' },
                    { name: 'Science', level: 4, group: 'research' },
                    { name: 'Metallurgy', level: 4, group: 'research' },
                    { name: 'Research', level: 4, group: 'research' },
                    { name: 'Laboratory Operation', level: 4, group: 'research' },
                ],
                eve_text: ['Industry IV', 'Industry V', 'Advanced Industry I', 'Advanced Industry II', 'Advanced Industry III', 'Advanced Industry IV', 'Advanced Industry V', 'Mass Production V', 'Advanced Mass Production I', 'Advanced Mass Production II', 'Advanced Mass Production III', 'Advanced Mass Production IV', 'Advanced Mass Production V', 'Accounting IV', 'Broker Relations I', 'Broker Relations II', 'Broker Relations III', 'Broker Relations IV', 'Science I', 'Science II', 'Science III', 'Science IV', 'Metallurgy I', 'Metallurgy II', 'Metallurgy III', 'Metallurgy IV', 'Research I', 'Research II', 'Research III', 'Research IV', 'Laboratory Operation I', 'Laboratory Operation II', 'Laboratory Operation III', 'Laboratory Operation IV'].join('\n'),
            },
        },
        {
            key: 'navy',
            name: 'Navy hull builds',
            type_id: 73794,
            note: 'LP-store copies: no research',
            days_to_start: 5,
            basic: {
                days_line: '5 days from a new character',
                skills: [
                    { name: 'Industry', level: 3, group: 'build' },
                    { name: 'Mass Production', level: 4, group: 'slots' },
                    { name: 'Accounting', level: 3, group: 'sell' },
                    { name: 'Broker Relations', level: 3, group: 'sell' },
                    { name: 'Trade', level: 4, group: 'prerequisite' },
                ],
                eve_text: ['Industry I', 'Industry II', 'Industry III', 'Mass Production I', 'Mass Production II', 'Mass Production III', 'Mass Production IV', 'Trade I', 'Trade II', 'Trade III', 'Trade IV', 'Accounting I', 'Accounting II', 'Accounting III', 'Broker Relations I', 'Broker Relations II', 'Broker Relations III'].join('\n'),
            },
            advanced: {
                days_line: '110 more days after Basic',
                skills: [
                    { name: 'Industry', level: 5, group: 'build' },
                    { name: 'Advanced Industry', level: 5, group: 'build' },
                    { name: 'Mass Production', level: 5, group: 'slots' },
                    { name: 'Advanced Mass Production', level: 5, group: 'slots' },
                    { name: 'Accounting', level: 5, group: 'sell' },
                    { name: 'Broker Relations', level: 5, group: 'sell' },
                ],
                eve_text: ['Industry IV', 'Industry V', 'Advanced Industry I', 'Advanced Industry II', 'Advanced Industry III', 'Advanced Industry IV', 'Advanced Industry V', 'Mass Production V', 'Advanced Mass Production I', 'Advanced Mass Production II', 'Advanced Mass Production III', 'Advanced Mass Production IV', 'Advanced Mass Production V', 'Accounting IV', 'Accounting V', 'Broker Relations IV', 'Broker Relations V'].join('\n'),
            },
        },
        {
            key: 'reactions',
            name: 'Reactions',
            type_id: 30311,
            icon: true,
            note: 'Composites and polymers',
            days_to_start: 4,
            build_label: 'Run reactions',
            basic: {
                days_line: '4 days from a new character',
                skills: [
                    { name: 'Reactions', level: 3, group: 'build' },
                    { name: 'Mass Reactions', level: 4, group: 'slots' },
                    { name: 'Accounting', level: 3, group: 'sell' },
                    { name: 'Trade', level: 4, group: 'prerequisite' },
                ],
                eve_text: ['Reactions I', 'Reactions II', 'Reactions III', 'Mass Reactions I', 'Mass Reactions II', 'Mass Reactions III', 'Mass Reactions IV', 'Trade I', 'Trade II', 'Trade III', 'Trade IV', 'Accounting I', 'Accounting II', 'Accounting III'].join('\n'),
            },
            advanced: {
                days_line: '68 more days after Basic',
                skills: [
                    { name: 'Reactions', level: 5, group: 'build' },
                    { name: 'Mass Reactions', level: 5, group: 'slots' },
                    { name: 'Advanced Mass Reactions', level: 5, group: 'slots' },
                    { name: 'Accounting', level: 4, group: 'sell' },
                    { name: 'Broker Relations', level: 4, group: 'sell' },
                ],
                eve_text: ['Reactions IV', 'Reactions V', 'Mass Reactions V', 'Advanced Mass Reactions I', 'Advanced Mass Reactions II', 'Advanced Mass Reactions III', 'Advanced Mass Reactions IV', 'Advanced Mass Reactions V', 'Accounting IV', 'Broker Relations I', 'Broker Relations II', 'Broker Relations III', 'Broker Relations IV'].join('\n'),
            },
        },
    ] as IndustryPlan[],
}

// ---------------------------------------------------------------- blueprints

export const industry_blueprints = {
    cards: [
        { copy: false, label: 'Original · BPO', title: 'Runs forever', points: [{ text: 'Research it once, use it for years' }, { text: 'A member may copy it for you' }] },
        { copy: true, label: 'Copy · BPC', title: 'Fixed runs', points: [{ text: "Can't be researched", no: true }, { text: 'LP-store and T2 copies are always copies' }] },
    ] as { copy: boolean; label: string; title: string; points: { text: string; no?: boolean }[] }[],
    first_tag: 'Do this first',
    meters: [
        { title: 'Material efficiency to 10', value: '10% fewer', fill: 90, saved: 10, left: 'Materials per run', right: '90% of an unresearched blueprint', first: true },
        { title: 'Time efficiency to 20', value: '20% faster', fill: 80, saved: 0, left: 'Build time', right: 'Saves time, not ISK. It can wait.', first: false },
    ],
    lab_note: 'Research in the Amamake Sotiyo. Its lab rig makes research and copying 38% faster.',
    donts: [
        { title: "Don't build in volume from an unresearched original.", text: 'You throw away a tenth of your materials on every run.' },
        { title: "Don't buy an original before checking the library.", text: 'A member may already own it researched.' },
    ],
    next: 'Find a member who owns it.',
    next_button: 'Blueprint library',
}

// ---------------------------------------------------------------- costs

export const industry_math = {
    bom_title: 'One Hurricane, two ways',
    col_mineral: 'Mineral',
    col_npc: 'NPC station, unresearched',
    col_ours: 'Amamake Sotiyo, ME 10',
    // SDE base quantities, then ME 10 + Sotiyo hull 1% + lowsec ship rig 3.8%, rounded up.
    minerals: [
        { type_id: 34, name: 'Tritanium', base: 2_800_000, ours: 2_399_998 },
        { type_id: 35, name: 'Pyerite', base: 1_000_000, ours: 857_142 },
        { type_id: 36, name: 'Mexallon', base: 180_000, ours: 154_286 },
        { type_id: 37, name: 'Isogen', base: 20_000, ours: 17_143 },
        { type_id: 38, name: 'Nocxium', base: 8_000, ours: 6_858 },
        { type_id: 39, name: 'Zydrine', base: 2_000, ours: 1_715 },
        { type_id: 40, name: 'Megacyte', base: 400, ours: 343 },
    ],
    volume_label: 'Volume to ship',
    volume_npc: '40,104 m³',
    volume_ours: '34,375 m³',
    bom_note: 'A researched blueprint in our Sotiyo uses about 14% fewer minerals.',
    fall_title: 'Where the 57M goes',
    fall: [
        { label: 'The order pays', value: '57M', from: 0, width: 100, kind: 'pays' },
        { label: 'Materials, job fee and freight', value: '~51M', from: 0, width: 89.5, kind: 'cost' },
        { label: 'You keep', value: '~6M', from: 89.5, width: 10.5, kind: 'keep' },
    ] as { label: string; value: string; from: number; width: number; kind: 'pays' | 'cost' | 'keep' }[],
    fees: [
        { label: 'Freight for 34,375 m³ of minerals', value: '~15.5M' },
        { label: 'Job fee: our warzone upgrades halve it', value: 'Half price' },
        { label: 'Facility tax, on the job value', value: '0.75%' },
        { label: "CCP's SCC surcharge, on the job value", value: '4%' },
        { label: 'Sales tax, only if you sell on the market', value: '3.37%' },
    ],
    next: 'The planner adds all of this up for any item before you start.',
    next_button: 'Price it in the planner',
}

// ---------------------------------------------------------------- where

export const industry_where = {
    jita: { name: 'Jita', note: 'Buy minerals and parts' },
    freight: 'Alliance freight · 450 ISK/m³',
    amamake: { name: 'Amamake', note: 'Sotiyo · ships and research' },
    others: [
        { name: 'Huola', note: 'Sotiyo · ships', ours: true },
        { name: 'Gukarla, Resbroko', note: 'Azbels · capitals and parts', ours: false },
    ],
    gives: [
        { label: 'Hull bonus', value: '−1%', note: 'materials, any item' },
        { label: 'Ship rig', value: '−3.8%', note: 'materials, ships only' },
        { label: 'Job fee', value: 'Half', note: 'thanks to our warzone upgrades' },
        { label: 'Research speed', value: '+38%', note: 'in the Amamake Sotiyo' },
    ],
    note: 'Modules and ammo get the hull bonus only: no freeport fits those rigs. Holding the warzone keeps our job fees low, so the war you fly in pays you twice.',
    dont: { title: "Don't haul expensive cargo yourself.", text: 'Alliance freight is cheaper than PushX or Red Frog from Jita.' },
}

// ---------------------------------------------------------------- LP builds

export const industry_lp = {
    label: 'What 12,000 LP pays',
    rows: [
        { title: 'Sell it on the loyalty desk', note: '700 ISK each', value: '8.4M', width: (8.4 / 9.84) * 100, win: false },
        { title: 'Build a Thrasher Fleet Issue', note: 'about 820 ISK each, after everything', value: '~9.8M', width: 100, win: true },
    ],
    flow: [
        { title: 'Buy the copy', text: 'Tribal Liberation Force store, in Hek or Amo. Materials in Jita.' },
        { title: 'Ship it to Amamake', text: 'Everything on alliance freight.' },
        { title: 'Build and sell', text: 'In the Sotiyo. Sell in Amamake or fill an order line.' },
    ],
    note: 'The copy costs 12,000 LP and 3.5M, and the hull sells for about 18M in Jita. Navy hulls are also what we lose: in October 585 Thrasher Fleet Issues sold in Amamake and 1,083 died.',
    donts: [
        { title: "Don't start before your first billion.", text: 'Sell LP on the desk until you have the capital.' },
        { title: "Don't trust ISK/LP on a hull that barely sells.", text: "It isn't ISK until it sells." },
    ],
}

// ---------------------------------------------------------------- reactions

// Today's ISK by refinery is on the live tracker below this section, not here.
export const industry_reactions = {
    head: 'One character, 11 slots',
    head_start: 'To start',
    refineries: [
        { name: 'Basgerin', structure: 'Tatara', fee: '7.5%', start: '0.9B' },
        { name: 'Amamake', structure: 'Tatara', fee: '8.1%', start: '0.8B' },
        { name: 'Huola', structure: 'Tatara', fee: '11.3%', start: '0.5B' },
        { name: 'Auner', structure: "Helm's Deep", fee: '12.7%', start: '0.5B' },
        { name: 'Gukarla', structure: 'Athanor', fee: '5.1%', start: '0.7B' },
        { name: 'Resbroko', structure: 'Athanor', fee: '6.2%', start: '0.4B' },
    ],
    fee_suffix: 'fee',
    panel_note: 'Composites and polymers that always sell, Reactions V, Jita prices on 7 December, before structure tax.',
    steps: [
        { title: 'Train the slots', text: 'Mass Reactions V and Advanced Mass Reactions V give 11 slots, separate from your 11 build jobs. Reactions V makes every run 20% faster.' },
        { title: 'Pick a Tatara', text: 'Tataras run reactions 25% faster than Athanors. The tracker below shows which refinery pays the most today.' },
        { title: 'Buy the inputs in Jita', text: 'Moon materials plus 5 fuel blocks a run, on alliance freight.' },
        { title: 'Queue a day at a time', text: 'A run takes 1.4 hours on a Tatara, so one 17-run job fills a slot for a day.' },
    ],
    donts: [
        { title: "Don't sell into buy orders.", text: 'Most composites lose money at the instant price. Post sell orders.' },
        { title: "Don't fill slots with boosters.", text: 'Jita buys less than one slot of most boosters a day.' },
    ],
    next: 'Prices and fees move every hour. The tracker re-ranks every reaction for you.',
    tracker_button: 'Open the reactions tracker',
    wiki_button: 'Reactions on EVE University',
    wiki_href: 'https://wiki.eveuniversity.org/Reactions',
}

export const industry_tracker = {
    kicker: 'Live tool',
    title: 'Reactions tracker',
    sub: 'Every reaction, priced each hour at each of our refineries. Pick a refinery and fill your slots from the top.',
    partial: '/partials/reactions_tracker_component',
}

// ---------------------------------------------------------------- orders

export const industry_orders = {
    example: 'Example order line',
    item: { type_id: HURRICANE, name: 'Hurricane', note: 'Battlecruiser · build in Amamake' },
    figures: [
        { label: 'Pays each', value: '57M' },
        { label: 'You keep', value: '~6M' },
        { label: 'Deliver', value: 'Contract' },
    ],
    claimed: 'Claimed',
    claimed_taken: 45,
    claimed_yours: 15,
    claimed_note: 'Red is taken. Yellow is your claim. The rest is open.',
    claim_note: 'Claim only what you can build by the needed-by date.',
    claim: 'Claim',
    steps: [
        { title: 'Accept the terms', text: 'Read the orders onboarding once.' },
        { title: 'Claim part of a line', text: 'Some lines open with a claiming window. Claim before it closes.' },
        { title: 'Get the shopping list', text: 'Open the planner from your line.' },
        { title: 'Build and deliver', text: 'Build where the order says, then create the contract from your claim.' },
        { title: 'Invoice it', text: 'You are paid the order price.' },
    ],
    dont: { title: "Don't claim more than you can finish.", text: 'An unfinished claim holds up the fleet that ordered it.' },
    next: 'Fuel-block lines need planetary materials. If you run planets, the Supply tribe feeds them.',
    next_button: 'Open orders',
}

// ---------------------------------------------------------------- alts

export const industry_alts = {
    heading: 'Build jobs running at once',
    max: 100,
    rows: [
        { accounts: 1, label: 'One character', sub: 'Mass Production V, Advanced V', lo: 11, hi: 11, text: '11' },
        { accounts: 1, label: 'Three characters', sub: 'one account', lo: 33, hi: 33, text: '33', on: true },
        { accounts: 3, label: 'Three accounts', sub: 'nine characters', lo: 99, hi: 99, text: '99' },
    ],
    cost: {
        account_value: '1,110M',
        account_sub: 'a month, on a 12-month plan bought in a sale',
        head: 'Two more builders',
        value: 'Same account',
        sub: 'only one trains at a time, so inject or wait.',
    },
    rules: [
        { title: 'Train the builder skills first', text: 'Mass Production and Advanced Mass Production to V: 11 jobs each. Mass Reactions and Advanced Mass Reactions to V add 11 reaction slots.' },
        { title: 'Jobs run while you fleet', text: 'Start them on the builders, then log in your main.' },
        { title: "Don't fill slots with hulls nobody buys", text: 'Unsold ships are ISK stuck in a hangar. Check the Market Report.', no: true },
    ],
}

// ---------------------------------------------------------------- go deeper

export const industry_deeper = {
    reads: [
        { image: '/images/guides-cover-990.jpg', kind: 'Our guide', title: 'The ISK Ladder', text: 'Where industry sits next to plexing and abyssals.', guide_slug: 'isk-ladder' },
        { image: '/images/loyalty-points-cover.webp', kind: 'Our guide', title: 'Faction Warfare Loyalty Points', text: 'Selling LP, converting it yourself, and the pitfalls.', guide_slug: 'selling-loyalty-points' },
        { image: '/images/alliance-cover-990.jpg', kind: 'Our guide', title: 'Your First Billion ISK', text: 'Why plexing comes before industry in your first month.', guide_slug: 'onboarding-first-billion' },
        { image: '/images/industry-cover-990.jpg', kind: 'EVE University wiki', title: 'Industry', text: 'Skills, job slots and the industry window.', href: 'https://wiki.eveuniversity.org/Industry' },
        { image: '/images/ship-production-card.jpg', kind: 'EVE University wiki', title: 'Manufacturing', text: 'Job cost, cost indices and structure bonuses, worked through.', href: 'https://wiki.eveuniversity.org/Manufacturing' },
        { image: '/images/blueprint-cover-990y.jpg', kind: 'EVE University wiki', title: 'Blueprints', text: 'Originals, copies, and research in detail.', href: 'https://wiki.eveuniversity.org/Blueprints' },
    ] as { image: string; kind: string; title: string; text: string; guide_slug?: string; href?: string }[],
}
