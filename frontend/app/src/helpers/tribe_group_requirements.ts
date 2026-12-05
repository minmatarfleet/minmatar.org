/**
 * The group requirements editor's form state (#3001). The editor is a plain
 * htmx form: adding or removing a row posts the form and the partial renders
 * it again, so the rows travel as indexed fields:
 *   skill_type_<i>, skill_level_<i>   (i < skill_rows)
 *   ship_type_<i>, ship_loc_<i> (one per ticked location)   (i < ship_rows)
 */
import type { TribeGroupRequirement, TribeGroupRequirementIn } from '@dtypes/api.minmatar.org'

export interface DraftSkill { type_id: number | null, level: number }
export interface DraftShip { type_id: number | null, location_ids: number[] }
export interface RequirementDraft { skills: DraftSkill[], ships: DraftShip[] }

export type DraftOp = 'add_skill' | 'add_ship' | 'remove_skill' | 'remove_ship'

const MAX_ROWS = 50

const int_or_null = (value: FormDataEntryValue | null) => {
    const n = parseInt(String(value ?? ''))
    return Number.isFinite(n) && n > 0 ? n : null
}

const rows = (form: FormData, key: string) =>
    Math.min(MAX_ROWS, Math.max(0, parseInt(String(form.get(key) ?? '0')) || 0))

export function draft_from_form(form: FormData): RequirementDraft {
    return {
        skills: Array.from({ length: rows(form, 'skill_rows') }, (_, i) => ({
            type_id: int_or_null(form.get(`skill_type_${i}`)),
            level: Math.min(5, Math.max(1, parseInt(String(form.get(`skill_level_${i}`) ?? '5')) || 5)),
        })),
        ships: Array.from({ length: rows(form, 'ship_rows') }, (_, i) => ({
            type_id: int_or_null(form.get(`ship_type_${i}`)),
            location_ids: form.getAll(`ship_loc_${i}`).map(int_or_null).filter((n): n is number => n !== null),
        })),
    }
}

export function draft_from_requirement(requirement: TribeGroupRequirement | null | undefined): RequirementDraft {
    if (!requirement) return { skills: [{ type_id: null, level: 5 }], ships: [] }
    return {
        skills: requirement.qualifying_skills.map((s) => ({ type_id: s.skill_type_id, level: s.minimum_level })),
        ships: requirement.asset_types.map((a) => ({ type_id: a.type_id, location_ids: [...a.location_ids] })),
    }
}

export function apply_op(draft: RequirementDraft, op: DraftOp, index = -1): RequirementDraft {
    const without = <T>(list: T[]) => list.filter((_, i) => i !== index)
    switch (op) {
        case 'add_skill':
            return { ...draft, skills: [...draft.skills, { type_id: null, level: 5 }].slice(0, MAX_ROWS) }
        case 'add_ship':
            return { ...draft, ships: [...draft.ships, { type_id: null, location_ids: [] }].slice(0, MAX_ROWS) }
        case 'remove_skill':
            return { ...draft, skills: without(draft.skills) }
        case 'remove_ship':
            return { ...draft, ships: without(draft.ships) }
    }
}

export const is_draft_op = (value: string | null): value is DraftOp =>
    value === 'add_skill' || value === 'add_ship' || value === 'remove_skill' || value === 'remove_ship'

/** The API body: rows without a picked type are left out. */
export function draft_to_body(draft: RequirementDraft): TribeGroupRequirementIn {
    return {
        qualifying_skills: draft.skills
            .filter((s) => s.type_id !== null)
            .map((s) => ({ skill_type_id: s.type_id as number, minimum_level: s.level })),
        asset_types: draft.ships
            .filter((s) => s.type_id !== null)
            .map((s) => ({ type_id: s.type_id as number, location_ids: s.location_ids })),
    }
}

/** Every type id in the draft, to look their names up. */
export const draft_type_ids = (draft: RequirementDraft) =>
    [...draft.skills, ...draft.ships].map((row) => row.type_id).filter((id): id is number => id !== null)
