import type { CharacterTag } from '@dtypes/api.minmatar.org'

export interface CharacterRole {
    id:     number;
    label:  string;
    icon?:  string;
}

// Left to right as pilots read a fleet: what most characters fly first. Keyed by the role's
// `description`, its stable name in the API.
const ROLE_ICONS: [string, string][] = [
    ['dps', '/images/roles/damage.webp'],
    ['logistics', '/images/roles/logistics.webp'],
    ['support', '/images/roles/support.webp'],
    ['dread', '/images/roles/dread.webp'],
    ['carrier', '/images/roles/carrier.webp'],
    ['fax', '/images/roles/fax.webp'],
    ['hauler', '/images/roles/hauler.webp'],
    ['industry', '/images/roles/industry.webp'],
]

/** The site's roles in grid order. A role added in the admin goes last, without an icon. */
export function character_roles(tags: CharacterTag[]): CharacterRole[] {
    const position = (tag: CharacterTag) => {
        const index = ROLE_ICONS.findIndex(([name]) => name === tag.description)
        return index === -1 ? ROLE_ICONS.length : index
    }
    return [...tags]
        .sort((a, b) => position(a) - position(b) || a.id - b.id)
        .map((tag) => ({ id: tag.id, label: tag.title, icon: ROLE_ICONS[position(tag)]?.[1] }))
}
