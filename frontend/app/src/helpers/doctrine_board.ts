/**
 * The doctrines by where they are flown from, for the doctrine list and the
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
    const left = new Map(doctrines.map((doctrine) => [doctrine.id, doctrine]))
    const places:DoctrinePlace[] = (board?.places ?? []).map(({ kind, name, doctrines: rows }) => ({
        kind,
        name: name ?? null,
        items: rows.flatMap(({ doctrine_id, ready }) => {
            const doctrine = left.get(doctrine_id)
            left.delete(doctrine_id)
            return doctrine ? [{ doctrine, ready: ready ?? null }] : []
        }),
    }))
    // Nothing listed may go missing: one added between the two requests.
    const unplaced = [...left.values()].map((doctrine) => ({ doctrine, ready: null }))
    const last = places.find(({ kind }) => kind === (board ? 'elsewhere' : 'home'))
    if (last) last.items.push(...unplaced)
    else places.push({ kind: board ? 'elsewhere' : 'home', name: null, items: unplaced })
    return places
        .map((place) => ({ ...place, items: place.items.slice().sort(compare_items) }))
        .filter(({ items }) => items.length > 0)
}

export interface DoctrineSearchEntry {
    /** Lower case, to match against. */
    name:   string
    ships:  [ship_id:number, names:string][]
}

/** What the list's search looks through: the doctrine's name, then its ships, the shortest name first. */
export function search_entry(doctrine:DoctrineType):DoctrineSearchEntry {
    const ships = new Map<number, string>()
    const fittings = [
        doctrine.primary_fittings, doctrine.support_fittings, doctrine.utility_fittings,
        doctrine.secondary_fittings, doctrine.capitals_fittings, doctrine.alts_fittings ?? [],
    ].flat()
    for (const { ship_id, ship_name } of fittings)
        ships.set(ship_id, ship_name.toLowerCase())
    return {
        name: doctrine.name.toLowerCase(),
        ships: [...ships].sort(([, a], [, b]) => a.length - b.length),
    }
}
