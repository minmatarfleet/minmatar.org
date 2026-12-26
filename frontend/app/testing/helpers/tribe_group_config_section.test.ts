import { describe, expect, it } from 'vitest'
import { grant_changes, lock_changes, rules_patch } from '../../src/helpers/fetching/tribe_group_config_section'

function form(entries: [string, string][]) {
    return {
        get: (name: string) => entries.find(([key]) => key === name)?.[1] ?? null,
        getAll: (name: string) => entries.filter(([key]) => key === name).map(([, value]) => value),
    }
}

describe('Rules form patch', () => {
    it('reads every switch, so an unticked one is off', () => {
        expect(rules_patch(form([
            ['required_token_type', 'Industry'],
            ['require_off_trial', 'on'],
            ['allowed_affiliation_ids', '3'],
            ['allowed_affiliation_ids', '7'],
            ['allowed_affiliation_ids', '3'],
            ['invite_only', 'on'],
            ['fleets_enabled', 'on'],
        ]))).toEqual({
            required_token_type: 'Industry',
            require_off_trial: true,
            allowed_affiliation_ids: [3, 7],
            invite_only: true,
            posts_enabled: false,
            fleets_enabled: true,
            events_enabled: false,
            allow_open_fleets: false,
            allow_alliance_posts: false,
            roster_hidden: false,
        })
    })

    it('clears the token with an empty choice and drops bad affiliation ids', () => {
        const patch = rules_patch(form([['required_token_type', ''], ['allowed_affiliation_ids', 'x'], ['allowed_affiliation_ids', '-2']]))
        expect(patch.required_token_type).toBe('')
        expect(patch.allowed_affiliation_ids).toEqual([])
    })
})

describe('Lock and grant diffs', () => {
    it('lists only the locks that change', () => {
        const current = [{ id: 1, locked: true }, { id: 2, locked: false }, { id: 3, locked: false }]
        expect(lock_changes(current, [1, 3])).toEqual([{ id: 3, locked: true }])
        expect(lock_changes(current, [])).toEqual([{ id: 1, locked: false }])
    })

    it('lists only the grants that change, and skips features not set up', () => {
        const current = [
            { code: 'a', granted: true, available: true },
            { code: 'b', granted: false, available: true },
            { code: 'c', granted: false, available: false },
        ]
        expect(grant_changes(current, ['b', 'c'])).toEqual([
            { code: 'a', granted: false },
            { code: 'b', granted: true },
        ])
    })
})
