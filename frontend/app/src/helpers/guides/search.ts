import { guide_name } from '@/data/guides/front'
import { getGuideCoverImage, cover_tile_image, guide_tile_ship } from '@/data/guides/covers'
import { guide_parts, type GuidePart, type GuideParts } from '@/data/guides/parts'
import { guidePath } from '@/data/guides/urls'
import { get_type_render } from '@helpers/eve_image'

export const GUIDE_SEARCH_MIN = 2
export const GUIDE_SEARCH_MAX = 60
const MAX_RESULTS = 12

export interface GuideSearchResult {
    /** The part of the guide that matched, or the guide itself. */
    title:      string
    /** The guide the part is in, or the guide's category. */
    subtitle:   string
    /** Opens the guide at the part. */
    path:       string
    image:      string
}

const tidy = (text: string) => text
    .normalize('NFD')
    .replace(/[\u0300-\u036f'’‘]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()

/** The search as typed, without the spaces around it and cut to a length worth searching. */
export const search_text = (raw: string | null | undefined): string =>
    (raw ?? '').replace(/\s+/g, ' ').trim().slice(0, GUIDE_SEARCH_MAX).trim()

/** Every word starts a word in the text, so "fit" finds "fitting" but not "profit". */
const has_words = (text: string, words: string[]) => words.every((word) => ` ${text}`.includes(` ${word}`))

/** 0 is the exact name, 1 starts with the search, 2 has its words; null is no match. */
function name_rank(name: string, query: string, words: string[]): number | null {
    if (name === query) return 0
    if (name.startsWith(query)) return 1
    return has_words(name, words) ? 2 : null
}

const TEXT_RANK = 10

interface IndexedPart { part: GuidePart; name: string; text: string }
interface IndexedGuide { source: GuideParts; names: string[]; name: string; text: string; parts: IndexedPart[] }

let cached: IndexedGuide[] | null = null

function index(): IndexedGuide[] {
    cached ??= guide_parts().map((source) => ({
        source,
        name: tidy(guide_name(source.guide)),
        names: [tidy(guide_name(source.guide)), tidy(source.guide.title)],
        text: tidy(`${source.guide.title} ${source.guide.excerpt} ${source.intro}`),
        parts: source.parts.map((part) => ({ part, name: tidy(part.title), text: tidy(part.text) })),
    }))
    return cached
}

const count_of = (text: string, word: string) => ` ${text}`.split(` ${word}`).length - 1

/**
 * The parts of guides a search finds, best first: names, then text. A guide
 * answers with every part named after the search; only when none is does it
 * answer with the one part that says it most.
 */
export function search_guides(raw: string): GuideSearchResult[] {
    const query = tidy(search_text(raw))
    if (query.replace(/ /g, '').length < GUIDE_SEARCH_MIN) return []
    const words = query.split(' ')

    const found: (GuideSearchResult & { rank: number })[] = []
    for (const { source: { guide }, names, name, text, parts } of index()) {
        const path = guidePath(guide.slug)
        const guide_image = (ship_id = guide_tile_ship(guide.slug)) =>
            ship_id ? get_type_render(ship_id, 256) : cover_tile_image(getGuideCoverImage(guide))
        const whole = (rank: number) => ({ rank, title: guide_name(guide), subtitle: guide.category, path, image: guide_image() })
        const at = ({ part }: IndexedPart, rank: number) =>
            ({ rank, title: part.title, subtitle: guide_name(guide), path: `${path}#${part.id}`, image: guide_image(part.ship_id) })

        const guide_ranks = names.map((entry) => name_rank(entry, query, words)).filter((rank) => rank !== null)
        const named = parts.flatMap((entry) => {
            const rank = name_rank(entry.name, query, words)
            return rank === null ? [] : [at(entry, rank)]
        })
        if (guide_ranks.length) found.push(whole(Math.min(...guide_ranks)))
        if (guide_ranks.length || named.length) {
            found.push(...named)
            continue
        }

        const said = parts
            .filter((entry) => has_words(`${name} ${entry.name} ${entry.text}`, words) && words.some((word) => has_words(`${entry.name} ${entry.text}`, [word])))
            .map((entry) => ({ entry, times: words.reduce((sum, word) => sum + count_of(entry.text, word), 0) }))
            .sort((a, b) => b.times - a.times)[0]
        if (said) found.push(at(said.entry, TEXT_RANK))
        else if (has_words(text, words)) found.push(whole(TEXT_RANK))
    }

    return found
        .sort((a, b) => a.rank - b.rank)
        .slice(0, MAX_RESULTS)
        .map(({ rank: _rank, ...result }) => result)
}
