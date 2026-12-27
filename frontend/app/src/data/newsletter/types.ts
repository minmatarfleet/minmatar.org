/**
 * One monthly newsletter issue. Copy lives in the issue file (English only,
 * like the warzone reports); page and meta titles live in i18n.
 *
 * Short strings marked `html` may hold <b>, <q> and <a> markup written by us.
 */

export interface NewsletterLink {
    label: string
    href: string
    /** Second-tier button next to the primary one. */
    secondary?: boolean
}

export interface NewsletterCta {
    links: NewsletterLink[]
    /** Short note beside the buttons. html */
    note?: string
}

export interface NewsletterFigure {
    src: string
    width: number
    height: number
    alt: string
    caption: string
    /** Let a landscape image use the full column instead of the text width. */
    wide?: boolean
    /** A video post this image is the still of: a click plays the post in the content viewer. */
    post?: { post_id: number; slug: string; title: string }
}

/** A member credited for reporting or asking for an item. */
export interface NewsletterCredit {
    character_id: number
    character_name: string
    /** e.g. "Reported by" or "Asked for by". */
    verb: string
}

export interface NewsletterItem {
    title: string
    /** html */
    text: string
    credit?: NewsletterCredit
    /** The feature's page: a small "Check it out" link under the text. */
    href?: string
}

/** A "You asked · Q3 survey" style callout. */
export interface NewsletterCallout {
    tag: string
    /** html */
    text: string
}

export interface NewsletterPilot {
    character_id: number
    character_name: string
    note: string
}

export interface NewsletterPanel {
    title: string
    /** html paragraphs */
    paragraphs: string[]
    pilots?: NewsletterPilot[]
}

export interface NewsletterVideo {
    kicker: string
    title: string
    text: string
    url: string
    thumbnail: string
    thumbnail_alt: string
    /** Where the play badge sits so it clears the thumbnail's own title. */
    play_position?: 'center' | 'top-right'
    cta: NewsletterCta
    /** Discord username to copy, shown under the text. */
    copy_username?: { label: string; username: string }
    /** Not published yet: no link, play badge or buttons, and a Placeholder tag. */
    placeholder?: boolean
}

export interface NewsletterStat {
    value: string
    label: string
}

export interface NewsletterNight {
    date_label: string
    title: string
    fc_name: string
    fc_character_id: number
    pilots: number
    isk_destroyed: string
    isk_lost: string
}

export interface NewsletterFc {
    character_id: number
    character_name: string
    fleets: number
    first_fleets: boolean
}

/** FCs who led one kind of fleet, e.g. strategic fleets or a tribe's fleets. */
export interface NewsletterFcGroup {
    title: string
    fcs: NewsletterFc[]
}

export interface NewsletterOrder {
    /** One ship line of an industry order. */
    type_id: number
    ship: string
    quantity: number
    status: 'delivered' | 'in_progress'
    status_label: string
    /** Share delivered, 0–100. */
    progress: number
    /** Short call-out, e.g. how many still need a builder. */
    note?: string
    builders: { character_id: number; character_name: string }[]
}

interface NewsletterSectionBase {
    /** Anchor id, also used by the contents strip. */
    id: string
    toc_label: string
    kicker: string
    title: string
}

export interface NewsletterFeatureSection extends NewsletterSectionBase {
    kind: 'feature'
    /**
     * split: screenshot beside the list (split-reverse puts it on the right).
     * story: panel beside the list, then the screenshots full width.
     * wide: screenshots full width, then the list in a row of columns.
     */
    layout?: 'split' | 'split-reverse' | 'story' | 'wide'
    lede?: string
    panel?: NewsletterPanel
    callout?: NewsletterCallout
    figures?: NewsletterFigure[]
    /** Short single-column list, used under a figure. */
    list?: NewsletterItem[]
    aside?: NewsletterCallout
    cta?: NewsletterCta
}

export interface NewsletterHitsSection extends NewsletterSectionBase {
    kind: 'hits'
    callout?: NewsletterCallout
    /** One figure spans the column; two sit side by side. */
    figures?: NewsletterFigure[]
    orders?: { title: string; orders: NewsletterOrder[] }
    figures_after_orders?: NewsletterFigure[]
    items: NewsletterItem[]
    cta?: NewsletterCta
}

export interface NewsletterRollupSection extends NewsletterSectionBase {
    kind: 'rollup'
    stats: NewsletterStat[]
    nights_title: string
    nights: NewsletterNight[]
    fcs_title: string
    /** One list of FCs, or `fc_groups` to list them by the kind of fleet they led. */
    fcs?: NewsletterFc[]
    fc_groups?: NewsletterFcGroup[]
    welcome?: NewsletterCallout
    cta?: NewsletterCta
}

export interface NewsletterVideoSection extends NewsletterSectionBase {
    kind: 'video'
    video: NewsletterVideo
}

export interface NewsletterReadingSection extends NewsletterSectionBase {
    kind: 'reading'
    books: { title: string; text: string; href: string; tag?: string }[]
}

/** One tribe group with a chief seat to fill. */
export interface NewsletterOpenSeat {
    group: string
    /** The group's Members tab, where pilots volunteer. */
    href: string
    seats: ('USTZ' | 'EUTZ')[]
}

/** Tribe news, then every open chief seat, tribe by tribe. */
export interface NewsletterRolesSection extends NewsletterSectionBase {
    kind: 'roles'
    lede?: string
    /** The changelog, one block per tribe (or "Every group"), each a short list. */
    changes: { title: string; items: string[] }[]
    seats_title: string
    /** html */
    seats_lede?: string
    tribes: { name: string; groups: NewsletterOpenSeat[] }[]
    callout?: NewsletterCallout
    cta?: NewsletterCta
}

/** One feature inside a features section: a subheading, a few briefs and a button. */
export interface NewsletterFeatureBlock {
    kicker: string
    title: string
    /** A short paragraph, for a block that is a card rather than a list. html */
    text?: string
    items?: NewsletterItem[]
    cta?: NewsletterCta
}

/** Every new feature in one contained section, so the issue doesn't run on as one section per feature. */
export interface NewsletterFeaturesSection extends NewsletterSectionBase {
    kind: 'features'
    lede?: string
    blocks: NewsletterFeatureBlock[]
}

export type NewsletterSection =
    | NewsletterRolesSection
    | NewsletterFeaturesSection
    | NewsletterFeatureSection
    | NewsletterHitsSection
    | NewsletterRollupSection
    | NewsletterVideoSection
    | NewsletterReadingSection

export interface NewsletterIssue {
    slug: string
    permalink_path: string
    published_at: Date
    cover_image: string
    /** 1200x630 card used for link previews (Discord, Reddit, search). */
    share_image: string
    /** Masthead line above the title, e.g. "What's new on my.minmatar.org". */
    eyebrow: string
    period_label: string
    /** The month in one line, for the Reports tab of Our content. No full stop. */
    headline: string
    dek: string
    /** Video shown above the contents strip. */
    lead_video?: NewsletterVideo
    sections: NewsletterSection[]
    footer: {
        thanks: string
        /** html */
        help?: string
    }
}
