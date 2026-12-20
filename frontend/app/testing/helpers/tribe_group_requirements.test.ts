import { describe, expect, it } from 'vitest'
import {
    apply_op,
    draft_from_form,
    draft_from_requirement,
    draft_to_body,
    draft_type_ids,
    is_draft_op,
} from '@helpers/tribe_group_requirements'

const form = (entries: [string, string][]) => {
    const data = new FormData()
    for (const [key, value] of entries) data.append(key, value)
    return data
}

describe('the requirements editor form', () => {
    it('reads the indexed rows back', () => {
        const draft = draft_from_form(form([
            ['skill_rows', '2'], ['skill_type_0', '20525'], ['skill_level_0', '4'], ['skill_type_1', ''], ['skill_level_1', '9'],
            ['ship_rows', '1'], ['ship_type_0', '19722'], ['ship_loc_0', '1022167642188'], ['ship_loc_0', 'x'],
        ]))
        expect(draft).toEqual({
            skills: [{ type_id: 20525, level: 4 }, { type_id: null, level: 5 }],
            ships: [{ type_id: 19722, location_ids: [1022167642188] }],
        })
    })

    it('caps the number of rows a form can claim', () => {
        expect(draft_from_form(form([['skill_rows', '100000']])).skills).toHaveLength(50)
    })

    it('starts a new requirement with one empty skill row, and loads an existing one', () => {
        expect(draft_from_requirement(null)).toEqual({ skills: [{ type_id: null, level: 5 }], ships: [] })
        expect(draft_from_requirement({
            id: 1,
            locked: false,
            qualifying_skills: [{ skill_type_id: 3, skill_name: 'X', minimum_level: 2 }],
            asset_types: [{ type_id: 4, type_name: 'Y', location_ids: [9] }],
        })).toEqual({ skills: [{ type_id: 3, level: 2 }], ships: [{ type_id: 4, location_ids: [9] }] })
    })

    it('adds and removes rows', () => {
        const start = draft_from_requirement(null)
        const added = apply_op(apply_op(start, 'add_skill'), 'add_ship')
        expect(added.skills).toHaveLength(2)
        expect(added.ships).toHaveLength(1)
        expect(apply_op(added, 'remove_skill', 0).skills).toHaveLength(1)
        expect(apply_op(added, 'remove_ship', 0).ships).toHaveLength(0)
        expect(is_draft_op('add_ship')).toBe(true)
        expect(is_draft_op('save')).toBe(false)
    })

    it('sends only rows with a picked type', () => {
        const draft = { skills: [{ type_id: 3, level: 2 }, { type_id: null, level: 5 }], ships: [{ type_id: null, location_ids: [1] }] }
        expect(draft_to_body(draft)).toEqual({
            qualifying_skills: [{ skill_type_id: 3, minimum_level: 2 }],
            asset_types: [],
        })
        expect(draft_type_ids(draft)).toEqual([3])
    })
})
