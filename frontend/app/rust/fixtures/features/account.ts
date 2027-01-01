import type { CharacterRoles, CharacterTag, MyDualCitizen } from '@dtypes/api.minmatar.org'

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

/** A pilot flagged as a dual citizen, with no other character on the account. */
export const dual_citizen_asked: MyDualCitizen = { flagged: true, linked: null, suggested: null, answered: false }

/** The same, with an invented alt that flies in another group already on the account. */
export const dual_citizen_suggested: MyDualCitizen = {
    ...dual_citizen_asked,
    suggested: { character_id: 2112954534, character_name: 'Ivo Marr', corporation_id: 98423201, corporation_name: 'Frostpeak Survey', alliance_id: 99011978 },
}

/** That alt, linked. */
export const dual_citizen_linked_character = dual_citizen_suggested.suggested!
