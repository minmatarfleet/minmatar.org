/**
 * What the fittings page lists, and where: one area at a time, new player
 * friendly fits first, then tech 1, then the rest. A fit's tags decide its
 * areas; a structure goes under Structures, and a fit no area holds under
 * Other, so every fit can be reached.
 */
import type { FittingItem } from '@dtypes/layout_components'
import { short_fit_name } from '@helpers/doctrine_groups'
import { fitting_tag_label } from '@helpers/fitting_tags'
import { SHIP_SIZES, ship_group_index, ship_size_rank, type ShipSize } from '@helpers/ship_groups'

/** In the order of the tabs and the tiles. The hull is the picture on the area's tile; `more` areas are in the tabs' More menu. */
export const FITTING_AREAS = [
    { id: 'solo', hull: 587, more: false },
    { id: 'small_gang', hull: 17634, more: false },
    { id: 'fleet_composition', hull: 24702, more: false },
    { id: 'capitals', hull: 19722, more: false },
    { id: 'faction_warfare', hull: 626, more: true },
    { id: 'industry', hull: 17478, more: true },
    { id: 'exploration', hull: 605, more: true },
    { id: 'pve', hull: 12005, more: true },
    { id: 'structures', hull: 35833, more: true },
    { id: 'other', hull: 588, more: true },
] as const

export type FittingArea = typeof FITTING_AREAS[number]['id']

export const FITTING_AREA_COOKIE = 'fittings_area'

/** Fewer fits than this are read at a glance, without a choice of size. */
const SIZES_FROM = 13

export interface BrowseFit {
    id:             number
    name:           string
    full_name:      string
    ship_id:        number
    areas:          FittingArea[]
    size:           ShipSize | null
    /** "Kite", and in search results "Kite, assault frigate". */
    style:          string
    ship_type:      string
    new_player:     boolean
    /** Lower case; a search looks for each of its words in here. */
    search:         string
}

type Translate = (key:string) => string

const is_area = (id:string | null | undefined):id is FittingArea => FITTING_AREAS.some((area) => area.id === id)

function areas_of(fitting:FittingItem):FittingArea[] {
    if (fitting.is_structure) return ['structures']
    const areas = (fitting.areas ?? []).filter(is_area)
    return areas.length > 0 ? areas : ['other']
}

export function browse_fits(fittings:FittingItem[], t:Translate):BrowseFit[] {
    const rank = (fitting:FittingItem) =>
        fitting.tags?.includes('new_player_friendly') ? 0 : (fitting.ship_meta ?? 'Tech I') === 'Tech I' ? 1 : 2
    return [...fittings]
        .sort((a, b) =>
            rank(a) - rank(b)
            || ship_group_index(a.ship_type) - ship_group_index(b.ship_type)
            || a.ship_name.localeCompare(b.ship_name)
            || a.fitting_name.localeCompare(b.fitting_name, undefined, { numeric: true }))
        .map((fitting) => {
            const size = ship_size_rank(fitting.ship_type)
            const style = fitting.style ? fitting_tag_label(fitting.style, t) : ''
            return {
                id: fitting.id,
                name: short_fit_name(fitting.fitting_name),
                full_name: fitting.fitting_name,
                ship_id: fitting.ship_id,
                areas: areas_of(fitting),
                size: size === null ? null : SHIP_SIZES[size],
                style,
                ship_type: fitting.ship_type,
                new_player: rank(fitting) === 0,
                search: [fitting.fitting_name, fitting.ship_name, fitting.ship_type, ...(fitting.tags ?? []).map((tag) => fitting_tag_label(tag, t))].join(' ').toLowerCase(),
            }
        })
}

/** The areas to offer: all of them, but Other only while a fit is in it. */
export const browse_areas = (fits:BrowseFit[]) =>
    FITTING_AREAS.filter(({ id }) => id !== 'other' || fits.some(({ areas }) => areas.includes('other')))

/** The ship sizes in an area with their counts, or none when there is little to choose from. */
export function browse_sizes(fits:BrowseFit[], area:FittingArea | null):{ size:ShipSize, count:number }[] {
    const listed = fits.filter(({ areas }) => area && areas.includes(area))
    const sizes = SHIP_SIZES
        .map((size) => ({ size, count: listed.filter((fit) => fit.size === size).length }))
        .filter(({ count }) => count > 0)
    // A hull without a size would be out of reach behind the sizes.
    return listed.length < SIZES_FROM || sizes.length < 2 || listed.some(({ size }) => !size) ? [] : sizes
}

/**
 * What the URL asks for, else the last area picked. `tag` and `ship_type` are
 * the filters the page had before (#3802): shared links still find the fits.
 */
export function browse_start(params:URLSearchParams, last_area:string | undefined, t:Translate):{ area:FittingArea | null, query:string } {
    const [area, tag, ship_type] = ['area', 'tag', 'ship_type'].map((name) => params.get(name))
    const asked = [area, tag, ship_type].find(is_area)
    const query = params.get('q')
        ?? (asked ? null : tag && tag !== '-1' ? fitting_tag_label(tag, t) : ship_type && ship_type !== '-1' ? ship_type : null)
        ?? ''
    return { area: asked ?? (is_area(last_area) ? last_area : null), query: query.trim() }
}

const words_of = (query:string) => query.toLowerCase().split(/\s+/).filter(Boolean)

/** Whether a fit is listed: by the search in every area, else by the area and size. */
export function browse_shows(fit:BrowseFit, { area, size, query }:{ area:FittingArea | null, size:ShipSize | null, query:string }):boolean {
    const words = words_of(query)
    if (words.length > 0) return words.every((word) => fit.search.includes(word))
    return area !== null && fit.areas.includes(area) && (size === null || fit.size === size)
}

/** Where the fits download as one XML file: the given ones, or every fit. */
export const fittings_xml_url = (ids:number[] = []) =>
    ['/api/fittings/fittings.xml', new URLSearchParams(ids.map((id) => ['ids', String(id)])).toString()].filter(Boolean).join('?')

/** The ids the file can hold: a structure's fit is left out of it. */
export const download_ids = (fits:BrowseFit[]) =>
    fits.filter(({ areas }) => !areas.includes('structures')).map(({ id }) => id)
