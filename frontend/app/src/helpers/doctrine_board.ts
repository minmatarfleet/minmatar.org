/**
 * The doctrines by where they are flown from, for the tabs of the doctrine list and the
 * row at the foot of a doctrine's page. The backend says the places, which of
 * them this viewer may see named, and which doctrines they are ready for.
 */
import type { DoctrineBoard } from '@dtypes/api.minmatar.org'
import type { DoctrineType, DoctrineTypes } from '@dtypes/layout_components'
import { compare_doctrines } from '@helpers/doctrine_order'

export type DoctrinePlaceKind = DoctrineBoard['places'][number]['kind']

export interface DoctrineListItem {
    doctrine:   DoctrineType
    /** Null: signed out, or the site can't see the pilot's skills and ships. */
    ready:      boolean | null
}

export interface DoctrinePlace {
    kind:       DoctrinePlaceKind
    /** Null when the viewer may not be told where it is. */
    name:       string | null
    items:      DoctrineListItem[]
}

/** What the FC calls first comes first; inside a type, small hulls to large. */
const TYPE_ORDER:readonly DoctrineTypes[] = ['strategic', 'capital', 'non_strategic', 'experimental']

const compare_items = ({ doctrine: a }:DoctrineListItem, { doctrine: b }:DoctrineListItem) =>
    TYPE_ORDER.indexOf(a.type) - TYPE_ORDER.indexOf(b.type) || compare_doctrines(a, b)

/** Without a board (the request failed) every doctrine is under one unnamed place. */
export function doctrine_places(doctrines:DoctrineType[], board:DoctrineBoard | null):DoctrinePlace[] {
    const by_id = new Map(doctrines.map((doctrine) => [doctrine.id, doctrine]))
    const places:DoctrinePlace[] = (board?.places ?? []).map(({ kind, name, doctrines: rows }) => ({
        kind,
        name: name ?? null,
        items: rows.flatMap(({ doctrine_id, ready }) => {
            const doctrine = by_id.get(doctrine_id)
            return doctrine ? [{ doctrine, ready: ready ?? null }] : []
        }),
    }))
    // Nothing listed may go missing: one added between the two requests.
    const placed = new Set(places.flatMap(({ items }) => items.map(({ doctrine }) => doctrine.id)))
    const unplaced = doctrines.filter(({ id }) => !placed.has(id)).map((doctrine) => ({ doctrine, ready: null }))
    const home = places.find(({ kind }) => kind === 'home')
    if (home) home.items.push(...unplaced)
    else places.push({ kind: 'home', name: null, items: unplaced })
    return places
        .map((place) => ({ ...place, items: place.items.slice().sort(compare_items) }))
        .filter(({ items }) => items.length > 0)
}

/** Each doctrine under the first of its places only, for the row at the foot of a doctrine's page. */
export function each_doctrine_once(places:DoctrinePlace[]):DoctrinePlace[] {
    const seen = new Set<number>()
    return places
        .map((place) => ({
            ...place,
            items: place.items.filter(({ doctrine }) => !seen.has(doctrine.id) && seen.add(doctrine.id)),
        }))
        .filter(({ items }) => items.length > 0)
}

export interface DoctrineTab {
    /** `deployed`, `deployed-2`, `home`: the address never names a deployment to someone it is shared with. */
    id:     string
    place:  DoctrinePlace
}

/** The list's tabs, one for each place, and the open one: the asked one, or the first. */
export function doctrine_tabs(places:DoctrinePlace[], asked:string | null):{ tabs:DoctrineTab[], open:DoctrineTab | undefined } {
    const tabs = places.map((place, index) => {
        const before = places.slice(0, index).filter(({ kind }) => kind === place.kind).length
        return { id: before ? `${place.kind}-${before + 1}` : place.kind, place }
    })
    return { tabs, open: tabs.find(({ id }) => id === asked) ?? tabs[0] }
}

export const doctrines_path = (tab:string):string => `/ships/doctrines/?tab=${tab}`
