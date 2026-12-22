import type { CharacterRoles, CharacterTag } from '@dtypes/api.minmatar.org'

const role = (id: number, title: string, description: string): CharacterTag => ({ id, title, description, image_name: null })

/** The site's roles, in the order the API lists them (not the grid's). */
export const role_tags: CharacterTag[] = [
    role(1, 'Damage', 'dps'),
    role(2, 'Logistics', 'logistics'),
    role(3, 'Dreadnought', 'dread'),
    role(4, 'FAX', 'fax'),
    role(5, 'Carrier', 'carrier'),
    role(6, 'Hauler', 'hauler'),
    role(7, 'Industry', 'industry'),
    role(8, 'Support', 'support'),
]

const pilot = (character_id: number, character_name: string, role_ids: number[], more: Partial<CharacterRoles> = {}): CharacterRoles => ({
    character_id, character_name, role_ids, is_primary: false, filled_from_skills: false, ...more,
})

export const characters_with_roles: CharacterRoles[] = [
    pilot(123456, 'Test Pilot', [1, 8], { is_primary: true }),
    pilot(123457, 'Alt Pilot', [2, 3]),
    pilot(123458, 'Vessa Korder', []),
]

export const new_character = pilot(123459, 'Teo Harrowind', [2, 3], { filled_from_skills: true })
