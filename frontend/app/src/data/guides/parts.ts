/**
 * Every guide cut into the parts a reader can jump to, with the words in each:
 * what guide search looks through. A part's id is the anchor on its page.
 *
 * Markdown guides are cut at their `##` headings. The other guides are read
 * from the data files their pages render, so a new section is searchable once
 * it is in the guide's section list.
 */
import { getGuideBySlug, guides } from '@/data/guides'
import type { GuideMeta } from '@/data/guides/types'
import { guide as destroyer_guide } from '@/data/navy-destroyer-metagame/guide'
import { guide as frigate_guide } from '@/data/navy-frigate-guide/guide'
import { guide as cruiser_guide } from '@/data/faction-warfare-cruiser-guide/guide'
import * as carrier from '@/data/carrier-guide/content'
import * as dreadnought from '@/data/dreadnought-guide/content'
import * as fax from '@/data/fax-guide/content'
import * as abyss from '@/data/isk-guides/abyss'
import * as faction_warfare from '@/data/isk-guides/faction-warfare'
import * as industry from '@/data/isk-guides/industry'
import { get_fleet_role_by_guide, resolved_guide } from '@/data/fleet-roles'
import type { ShipGuideConfig } from '@/data/ship-guide/types'
import { extractMarkdownSections } from '@helpers/pageProgress'
import { ui } from '@i18n/ui'

export interface GuidePart {
    /** The anchor on the guide's page. */
    id:         string
    title:      string
    /** Everything written in the part, as plain text. */
    text:       string
    /** The hull a ship guide's part is about. */
    ship_id?:   number
}

export interface GuideParts {
    guide:  GuideMeta
    /** What the guide says about itself, before its first part. */
    intro:  string
    parts:  GuidePart[]
}

const plain = (text: string) => text
    .replace(/<[^>]+>/g, ' ')
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[*_`#>|]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()

/** The sentences in a guide's data: every string in it that isn't an address, an id or a file. */
function words_in(value: unknown): string {
    if (typeof value === 'string') return /^(https?:|\/|#)/.test(value) ? '' : plain(value)
    if (Array.isArray(value)) return value.map(words_in).filter(Boolean).join(' ')
    if (value && typeof value === 'object')
        return Object.entries(value)
            .filter(([key]) => !['id', 'slug', 'image', 'src', 'url', 'href'].includes(key))
            .map(([, entry]) => words_in(entry))
            .filter(Boolean)
            .join(' ')
    return ''
}

/** Cut markdown at its `##` headings; the ids are the ones the page gives them. */
export function markdown_parts(markdown: string): { intro: string; parts: GuidePart[] } {
    const [intro, ...bodies] = markdown.split(/^##\s+.+$/m)
    const sections = extractMarkdownSections(markdown)
    return {
        intro: plain(intro),
        parts: sections.map((section, index) => ({ ...section, title: plain(section.title), text: plain(bodies[index] ?? '') })),
    }
}

type Section = { id: string; title: string }

const from_sections = (sections: Section[], content: Record<string, unknown>): GuidePart[] =>
    sections.map(({ id, title }) => ({ id, title, text: words_in(content[id]) }))

/** Matchups are left out: they name every other ship, so each part would answer for all of them. */
function ship_guide_parts(guide: ShipGuideConfig): GuidePart[] {
    const content: Record<string, unknown> = {
        introduction: guide.introduction,
        considerations: [guide.considerations, guide.consideration_bullets],
        disclaimers: guide.disclaimers,
        summary: guide.metagame_summary,
        glossary: guide.glossary,
    }
    return guide.sections.map(({ id, title }) => {
        const ship = guide.ships.find((entry) => entry.id === id)
        return ship
            ? { id, title: ship.name, text: words_in([ship.shortName, ship.tagline, ship.sections]), ship_id: ship.shipId }
            : { id, title, text: words_in(content[id]) }
    })
}

const ui_text = (key: string) => (ui.en as Record<string, string>)[key] ?? ''
const ui_texts = (prefix: string) => Object.entries(ui.en as Record<string, string>)
    .filter(([key]) => key.startsWith(prefix))
    .map(([, text]) => text)

function role_parts(slug: string): GuidePart[] {
    const role = resolved_guide(get_fleet_role_by_guide(slug)!)
    const title = (id: string) => ui_text(`fleet_roles.section_${id}`)
    return [
        { id: 'why', title: title('why'), text: words_in([role.lede, role.why]) },
        { id: 'ladder', title: title(role.ship_jobs ? 'role_ships' : role.ships_from_doctrines ? 'ships' : 'ladder'), text: words_in([role.ladder, role.ladder_note, role.ship_jobs]) },
        ...role.lessons.map((lesson) => ({ id: `lesson-${lesson.id}`, title: lesson.title, text: words_in(lesson) })),
        { id: 'mistakes', title: title('mistakes'), text: words_in(role.mistakes) },
        { id: 'drills', title: title('drills'), text: words_in(role.drills) },
    ]
}

const mumble_parts = (): GuidePart[] => ['keys', 'setup', 'channels', 'trouble'].map((id) => ({
    id,
    title: ui_text(`mumble_guide.${id}.title`),
    text: words_in(ui_texts(`mumble_guide.${id}.`)),
}))

const record_parts = (): GuidePart[] => ['setup', 'fleet'].map((id) => ({
    id,
    title: ui_text(`record_guide.${id}.title`),
    text: words_in(ui_texts(`record_guide.${id}.`)),
}))

const CUSTOM_PARTS: Record<string, () => GuidePart[]> = {
    'navy-destroyer-metagame': () => ship_guide_parts(destroyer_guide),
    'navy-frigate-guide': () => ship_guide_parts(frigate_guide),
    'faction-warfare-cruiser-guide': () => ship_guide_parts(cruiser_guide),
    'carrier-guide': () => from_sections(carrier.guideSections, {
        overview: [carrier.overview, carrier.overviewReasons, carrier.overviewFollowUp],
        meta: carrier.metaBlocks,
        ships: [carrier.shipsLead, carrier.carrierHulls, carrier.carrierTiers.lead],
        fighters: carrier.fightersTable,
    }),
    'dreadnought-guide': () => from_sections(dreadnought.guideSections, {
        overview: dreadnought.overview,
        meta: dreadnought.metaBlocks,
        ships: [dreadnought.shipsLead, dreadnought.dreadHulls, dreadnought.tierLists.map((list) => list.lead)],
        guidance: [dreadnought.guidanceLead, dreadnought.guidanceReasons],
        crosstraining: [dreadnought.crosstrainingLead, dreadnought.crosstrainingRows],
    }),
    'force-auxiliary-carrier-guide': () => from_sections(fax.guideSections, {
        overview: [fax.overview, fax.metaBlocks],
        guidance: fax.guidanceLead,
    }),
    'faction-warfare-isk-guide': () => from_sections(faction_warfare.fw_sections, {
        loop: faction_warfare.fw_loop,
        sites: faction_warfare.fw_sites,
        ships: faction_warfare.fw_ships,
        friends: faction_warfare.fw_friends,
        alts: faction_warfare.fw_alts,
        math: faction_warfare.fw_math,
        sell: faction_warfare.fw_sell,
    }),
    'abyss-isk-guide': () => from_sections(abyss.abyss_sections, {
        loop: [abyss.abyss_heads.loop, abyss.abyss_loop],
        filaments: [abyss.abyss_heads.filaments, abyss.abyss_filaments],
        ships: [abyss.abyss_heads.ships, abyss.abyss_ships],
        rooms: [abyss.abyss_heads.rooms, abyss.abyss_rooms],
        group: [abyss.abyss_heads.group, abyss.abyss_group],
        alts: [abyss.abyss_heads.alts, abyss.abyss_alts],
        math: [abyss.abyss_heads.math, abyss.abyss_math],
        safety: [abyss.abyss_heads.safety, abyss.abyss_safety],
    }),
    'industry-isk-guide': () => from_sections(industry.industry_sections, {
        loop: industry.industry_loop,
        pick: industry.industry_pick,
        path: industry.industry_path,
        skills: industry.industry_skills,
        blueprints: industry.industry_blueprints,
        math: industry.industry_math,
        where: industry.industry_where,
        lp: industry.industry_lp,
        reactions: industry.industry_reactions,
        tracker: industry.industry_tracker,
        orders: industry.industry_orders,
        alts: industry.industry_alts,
    }),
    'mumble-guide': mumble_parts,
    'record-a-fight': record_parts,
}

function read_guide(guide: GuideMeta): GuideParts {
    const custom = CUSTOM_PARTS[guide.slug]
    if (custom) return { guide, intro: '', parts: custom() }
    if (get_fleet_role_by_guide(guide.slug)) return { guide, intro: '', parts: role_parts(guide.slug) }
    const markdown = getGuideBySlug(guide.slug)?.module.rawContent()
    return { guide, ...(markdown ? markdown_parts(markdown) : { intro: '', parts: [] }) }
}

let cached: GuideParts[] | null = null

/** Every guide a reader can open, including the ones the catalog leaves to another page (fleet roles, abyss fits). */
export function guide_parts(): GuideParts[] {
    cached ??= guides.filter((guide) => !guide.comingSoon && !guide.unlisted).map(read_guide)
    return cached
}
