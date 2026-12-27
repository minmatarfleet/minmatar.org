/**
 * The link pictures of single corporations, doctrines and campaigns. They are
 * files, made in one go by scripts/link_preview_item_pictures.mjs, which also
 * writes src/json/item_link_pictures.json (docs/link-previews.md).
 */
import made from '@json/item_link_pictures.json'
import type { DoctrineType } from '@dtypes/layout_components'

export type ItemKind = keyof typeof made

/** The small line on each kind's pictures. */
export const ITEM_PICTURE_LINES = {
    corporations: 'link_preview.corporation.line',
    doctrines: 'link_preview.doctrine.line',
    campaigns: 'link_preview.campaign.line',
} as const satisfies Record<ItemKind, string>

const MAX_SHIPS = 4

/** The picture made for it, or undefined: there is none yet, or it was renamed since. */
export function item_picture_path(kind: ItemKind, id: number | string, name: string): string | undefined {
    const names: Record<string, string> = made[kind]
    return Object.hasOwn(names, id) && names[id] === name ? `/images/link-previews/${kind}/${id}.jpg` : undefined
}

/** The hulls on a doctrine's picture: its first four, main ships before the rest. */
export function doctrine_ships(doctrine: DoctrineType): number[] {
    const fittings = [
        doctrine.primary_fittings, doctrine.secondary_fittings, doctrine.support_fittings,
        doctrine.utility_fittings, doctrine.alts_fittings, doctrine.capitals_fittings,
    ].flatMap((group) => group ?? [])
    return [...new Set(fittings.map(({ ship_id }) => ship_id))].slice(0, MAX_SHIPS)
}
