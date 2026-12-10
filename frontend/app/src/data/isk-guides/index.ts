/**
 * The ISK Generation guides: one hub (/learning/guides/isk-generation/) and
 * one page per way to make money. The hub reads the cards below; each guide's
 * own content lives in its section components under
 * components/blocks/isk-guide/<slug>/.
 */

export const ISK_HUB_SLUG = 'isk-generation'

/** Every income method ranked on one scale; the hub's second button. */
export const ISK_LADDER_SLUG = 'isk-ladder'

export type IskGuideSlug = 'faction-warfare' | 'abyss' | 'industry'

/** Every LP figure in the guides is sold to our loyalty desk at this rate. */
export const LP_DESK_RATE = 700

export interface IskGuideCard {
    slug: IskGuideSlug
    guide_slug: string
    name: string
    tagline: string
    /** Who should start here, shown above the guide's tile on the hub. */
    start_if: string
    hero_type_id: number
    first_ship: string
    first_ship_note: string
    pilots: string
    risk: string
    /** ISK an hour, first ship to best (millions). Null when the guide isn't paid by the hour. */
    isk_low: number | null
    isk_high: number | null
    isk_label: string
    /** Shown in place of the bar when the guide isn't paid by the hour. */
    isk_note?: string
}

export const isk_guides: IskGuideCard[] = [
    {
        slug: 'faction-warfare',
        guide_slug: 'faction-warfare-isk-guide',
        name: 'Faction Warfare',
        tagline: 'Hold plexes, sell the LP',
        start_if: 'New, alpha, want fights',
        hero_type_id: 16242,
        first_ship: 'Thrasher',
        first_ship_note: '5M · alpha',
        pilots: '1–5 pilots',
        risk: 'PvP: you will be hunted · 300M+ on 3 accounts',
        isk_low: 47,
        isk_high: 110,
        isk_label: '47–110M',
    },
    {
        slug: 'abyss',
        guide_slug: 'abyss-isk-guide',
        name: 'Abyss',
        tagline: 'Three rooms against a 20-minute clock',
        start_if: 'Alone, want the most ISK',
        hero_type_id: 602,
        first_ship: 'Kestrel',
        first_ship_note: '5M · alpha',
        pilots: '1–3 pilots',
        risk: 'Lose ship and pod if the clock runs out · ~573M on 3 accounts',
        isk_low: 13,
        isk_high: 400,
        isk_label: '13–400M',
    },
    {
        slug: 'industry',
        guide_slug: 'industry-isk-guide',
        name: 'Industry',
        tagline: 'Build the ships the warzone burns',
        start_if: 'Want to help the alliance build',
        hero_type_id: 24702,
        first_ship: 'Thrasher',
        first_ship_note: 'one blueprint, one skill',
        pilots: '1 pilot',
        risk: 'Building what nobody buys',
        isk_low: null,
        isk_high: null,
        isk_label: '~6M',
        isk_note: 'Profit per Hurricane built, not per hour',
    },
]

/** The hub's ISK-an-hour axis runs 0 to this many millions. */
export const ISK_AXIS_MAX = 400

export function get_isk_guide(slug: string): IskGuideCard | undefined {
    return isk_guides.find((guide) => guide.slug === slug)
}

export interface IskSectionRef {
    id: string
    /** Short label for the hero's section chips and the page progress list. */
    title: string
}
