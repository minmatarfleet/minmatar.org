/**
 * Our content (`/alliance/content/`): which tab a published post belongs on,
 * which series it is part of, and what its card says.
 *
 * Posts are sorted by their first tag. Titles fill the gaps, because most
 * videos carry only `Videos` whatever their series, and some newspapers and
 * copies of the monthly reports were posted under `Propaganda` or `Dispatches`.
 */
import type { PostListUI } from '@dtypes/layout_components'
import { eve_day_short } from '@helpers/date'
import { dedupe_posts } from '@helpers/landing'

export const CONTENT_TABS = ['latest', 'videos', 'posters', 'dispatches', 'reports', 'newspapers', 'comics'] as const
export type ContentTab = typeof CONTENT_TABS[number]
type PostTab = Exclude<ContentTab, 'latest' | 'reports'>

export interface ContentSeries {
    id:     string;
    name:   string;
    tab:    PostTab;
    /** The post tag that marks it. */
    tag:    string;
    /** A title that says so when the tag doesn't. */
    title?: RegExp;
    /** White on transparent, 96px high, `logo_width` wide. */
    logo:   string;
    logo_width: number;
}

export const CONTENT_SERIES: readonly ContentSeries[] = [
    { id: 'the-cope', name: 'The COPE', tab: 'videos', tag: 'The Cope', title: /\bthe cope\b/i, logo: '/images/content-series/the-cope.webp', logo_width: 231 },
    { id: 'metro-daily-news', name: 'Metro Daily News', tab: 'videos', tag: 'Metro Daily News', title: /^MDN E\d+/i, logo: '/images/content-series/metro-daily-news.webp', logo_width: 176 },
    { id: 'metropolis', name: 'Metropolis', tab: 'newspapers', tag: 'Metropolis', logo: '/images/content-series/metropolis.webp', logo_width: 468 },
    { id: 'frontlines', name: 'Frontlines', tab: 'newspapers', tag: 'Frontlines', logo: '/images/content-series/frontlines.webp', logo_width: 512 },
    { id: 'rust-and-blood', name: 'Rust and Blood', tab: 'comics', tag: 'Rust and Blood', logo: '/images/content-series/rust-and-blood.webp', logo_width: 739 },
    { id: 'waifu-wars', name: 'The Waifu Wars', tab: 'comics', tag: 'Waifu Wars', logo: '/images/content-series/waifu-wars.webp', logo_width: 690 },
]

const TAB_BY_TAG: Record<string, PostTab> = {
    'Videos': 'videos',
    'Propaganda': 'posters',
    'Dispatches': 'dispatches',
    ...Object.fromEntries(CONTENT_SERIES.map(({ tag, tab }) => [tag, tab])),
}

/** The monthly reports' Reddit posts. The Reports tab has the reports themselves. */
const MONTHLY_REPORT = /\b(monthly (frontline|warzone|amamake economic) report|amamake economic report)\b/i
const NEWSPAPER = /^\s*extra\b[\s!]*extra\b/i

export interface ContentCard {
    post:       PostListUI;
    tab:        PostTab;
    series:     string | null;
    /** What the card says: the title without its series, "AAR:" or "(Reddit)". */
    title:      string;
    /** A comic's chapter or episode. */
    number:     number | null;
    /** Width divided by height, or null when nobody has measured the picture. */
    ratio:      number | null;
}

/** Newest first, one card per story. Posts that belong on no tab are left out. */
export function content_cards(posts: PostListUI[]): ContentCard[] {
    const cards = posts.flatMap((post): ContentCard[] => {
        const tag = post.tags[0]
        let tab = TAB_BY_TAG[tag]
        if (!tab || (tab !== 'videos' && MONTHLY_REPORT.test(post.title))) return []
        if (tab === 'posters' && NEWSPAPER.test(post.title)) tab = 'newspapers'
        const series = CONTENT_SERIES.find((series) => series.tab === tab && (series.tag === tag || series.title?.test(post.title)))
        return [{
            post,
            tab,
            series: series?.id ?? null,
            ...card_title(post.title),
            ratio: post.image_width && post.image_height ? post.image_width / post.image_height : null,
        }]
    })

    // The copy that knows its series wins over one that doesn't.
    const by_series = [...cards.filter((card) => card.series), ...cards.filter((card) => !card.series)]
    const kept = new Set(dedupe_posts(by_series.map(({ post }) => post)).map((post) => post.post_id))
    return cards
        .filter(({ post }) => kept.has(post.post_id))
        .sort((a, b) => Date.parse(b.post.date_posted) - Date.parse(a.post.date_posted))
}

export const cards_on = (cards: ContentCard[], tab: PostTab, series: string | null = null): ContentCard[] =>
    cards.filter((card) => card.tab === tab && (!series || card.series === series))

/** The series a tab can be narrowed to; `null` for one it doesn't have. */
export const find_series = (tab: ContentTab, id: string | null | undefined): string | null =>
    ['videos', 'newspapers'].includes(tab) && CONTENT_SERIES.some((series) => series.tab === tab && series.id === id) ? id as string : null

export const eve_year = (date: Date | string): number => new Date(date).getUTCFullYear() - 1898

/** "Nov 29", with the EVE year when it isn't this one: "Jan 20, YC127". */
export function post_day(lang: string, date: string, now: Date = new Date()): string {
    const day = eve_day_short(lang, date)
    return eve_year(date) === eve_year(now) ? day : `${day}, YC${eve_year(date)}`
}

export function by_eve_year(cards: ContentCard[]): { year: number, cards: ContentCard[] }[] {
    const years = new Map<number, ContentCard[]>()
    for (const card of cards) {
        const year = eve_year(card.post.date_posted)
        years.set(year, [...(years.get(year) ?? []), card])
    }
    return [...years].map(([year, cards]) => ({ year, cards })).sort((a, b) => b.year - a.year)
}

/** Comics in reading order. */
export const reading_order = (cards: ContentCard[]): ContentCard[] =>
    [...cards].sort((a, b) =>
        (a.number ?? Infinity) - (b.number ?? Infinity) || Date.parse(a.post.date_posted) - Date.parse(b.post.date_posted)
    )

// Titles

const EDGE = String.raw`[\s\-–—:]*`

export function card_title(raw: string): { title: string, number: number | null } {
    let title = raw.trim()
        .replace(/\s*\((reddit)\)\s*$/i, '')
        .replace(/^AAR:\s*/i, '')
        .replace(new RegExp(`^EVE Online${EDGE}(?=\\S)`, 'i'), '')
        .replace(new RegExp(`^The Cope${EDGE}(?=\\S)`, 'i'), '')
        .replace(new RegExp(`^MDN E\\d+${EDGE}(?=\\S)`, 'i'), '')

    const chapter = /^(?:rust and blood|(?:the )?waifu wars)[\s\-–—]+(?:ch|e)\s*(\d+)[\s\-–—]*/i.exec(title)
    if (chapter) {
        title = title.slice(chapter[0].length)
            .replace(/[\s\-–—]*read from r2l.*$/i, '')
            .replace(/[\s\u2190-\u21ff\u2b00-\u2bff\u27a1\ufe0f]+$/u, '')
    }

    return { title: sentence_case(title) || raw.trim(), number: chapter ? Number(chapter[1]) : null }
}

/** Names a shouted title keeps when it is written out normally. */
const NAMES = [
    'EVE', 'CCP', 'PvP', 'FC', 'AT', 'LP', 'ISK', 'NPC', 'POS', 'YC', 'I-HUB', 'CSM',
    'CVA', 'FL33T', 'L3ARN', 'FRT', 'DRL', 'SEDIT', 'BIGAB', 'BUSA', 'SNUFF', 'MINMIL', 'AMARRMIL', 'CTRLV', 'SL0W', 'Y4CHT', 'INIT', 'RMT',
    'Minmatar', 'Matari', 'Amarr', 'Amarrian', 'Gallente', 'Caldari', 'Republic', 'Empire', 'Imperium', 'Goonswarm', 'Goons', 'Fraternity',
    'Rattini', 'Starkmanir', 'Angel', 'Cartel', 'Guristas', 'Serpentis', 'Sansha', 'EDENCOM', 'Triglavian', 'Reddit', 'YouTube',
    'Athanor', 'Tatara', 'Astrahus', 'Astra', 'Fortizar', 'Keepstar', 'Azbel', 'Raitaru', 'Sotiyo', 'Metenox',
    'Amamake', 'Auga', 'Vard', 'Dal', 'Hed', 'Hek', 'Rens', 'Jita', 'Kamela', 'Kourmonen', 'Sosala', 'Siseide', 'Aldodan', 'Evati', 'Eugidi',
    'Todifrauan', 'Lantorn', 'Arnher', 'Arnstur', 'Aset', 'Eszur', 'Oyonata', 'Tandoiras', 'Huola', 'Anka', 'Lamaa', 'Sahtogas', 'Ezzara',
    'Lulm', 'Teonusude', 'Frerstorn', 'Helgatild', 'Isbrabata', 'Kurniainen', 'Resbroko', 'Uisper', 'Hadozeko', 'Egmar', 'Ardar', 'Auner',
    'Brin', 'Gukarla', 'Emolgranlan', 'Hofjaldgund', 'Hadaugago', 'Bosboger', 'Lasleinur', 'Olfeim', 'Ontorn', 'Orfrold', 'Otraren', 'Ofstold',
    'Vimeini', 'Tzvi', 'Tannakan', 'Tararan', 'Sifilar', 'Saikamon', 'Roushzar', 'Raa', 'Oyeman', 'Netsalakka', 'Mehatoor', 'Labapi',
    'Komaa', 'Haras', 'Furskeshin', 'Arzad', 'Arayar', 'Anzalaisio', 'Halmah', 'Iesa', 'Sadana', 'Otelen', 'Kubinen',
    'Providence', 'Provi', 'Etherium', 'Reach', 'Metropolis', 'Heimatar', 'Molden', 'Heath', 'Curse', 'Devoid', 'Delve', 'Pochven',
    'Tama', 'Renarelle', 'Oicx', 'Heydieles', 'Nennamaila', 'Rakapas', 'Okkamon', 'Vlillirier',
]
const NAME_BY_WORD = new Map(NAMES.map((name) => [name.toLowerCase(), name]))

/**
 * A title in capitals, written out: "350B DOWN IN KAMELA" is "350B down in
 * Kamela". One that isn't shouting is left alone.
 */
export function sentence_case(title: string): string {
    const letters = title.replace(/[^\p{L}]/gu, '')
    const capitals = letters.replace(/[^\p{Lu}]/gu, '')
    if (letters.length < 4 || capitals.length / letters.length < 0.7) return title

    let starts = true
    return title.replace(/[\p{L}\p{N}][\p{L}\p{N}\-'’]*|[.!?]/gu, (word) => {
        if (/^[.!?]$/.test(word)) {
            starts = true
            return word
        }
        const begins = starts
        starts = false
        const [, stem, possessive] = /^(.*?)(['’]s)?$/iu.exec(word) as RegExpExecArray
        const name = NAME_BY_WORD.get(stem.toLowerCase())
        // A number with its unit (350B), a roman numeral or a code (KBP7-G) stays as it is.
        if (!name && (/\d/.test(stem) || /^[IVX]{2,}$/.test(stem))) return word
        const plain = `${name ?? stem.toLowerCase()}${(possessive ?? '').toLowerCase()}`
        return begins ? plain.charAt(0).toUpperCase() + plain.slice(1) : plain
    })
}

// The wall

export const WALL = { width: 1152, height: 300, gap: 12, unknown_ratio: 0.7 } as const

export interface WallRow {
    cards: ContentCard[];
    /** Share of the row left empty at its end, in the same unit as the ratios. */
    rest:  number;
}

export const wall_ratio = (card: ContentCard): number => card.ratio ?? WALL.unknown_ratio

/**
 * Rows of whole pictures at one height each, as wide as the page: a row takes
 * pictures until they fit at `WALL.height` or less. The last row keeps that
 * height and ends where its pictures do. `max_rows` stops after that many
 * full rows.
 */
export function wall_rows(cards: ContentCard[], max_rows = Infinity): WallRow[] {
    const rows: WallRow[] = []
    let row: ContentCard[] = []
    let ratios = 0
    const full = () => (WALL.width - (row.length - 1) * WALL.gap) / WALL.height

    for (const card of cards) {
        if (rows.length >= max_rows) return rows
        row.push(card)
        ratios += wall_ratio(card)
        if (ratios < full()) continue
        rows.push({ cards: row, rest: 0 })
        row = []
        ratios = 0
    }
    if (row.length && rows.length < max_rows) rows.push({ cards: row, rest: full() - ratios })
    return rows
}
