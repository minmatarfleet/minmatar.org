import { describe, expect, test } from 'vitest'

import { characters_to_fix, should_check_tokens } from '@helpers/token_fix'
import type { SummaryCharacter } from '@dtypes/api.minmatar.org'

const pilot = (over: Partial<SummaryCharacter>) => ({
    character_id: 1,
    character_name: 'Pilot',
    is_primary: false,
    token_status: 'ACTIVE',
    flags: [],
    ...over,
}) as SummaryCharacter

describe('characters_to_fix', () => {
    test('keeps expired and outdated characters: main, then expired, then by name', () => {
        const list = characters_to_fix([
            pilot({ character_id: 1, character_name: 'Bravo', flags: ['SCOPES_OUTDATED'] }),
            pilot({ character_id: 2, character_name: 'Alpha', flags: ['SCOPES_OUTDATED'] }),
            pilot({ character_id: 3, character_name: 'Charlie', token_status: 'SUSPENDED' }),
            pilot({ character_id: 4, character_name: 'Delta', is_primary: true, flags: ['SCOPES_OUTDATED'] }),
            pilot({ character_id: 5, character_name: 'Fine' }),
        ])
        expect(list.map((c) => c.character_id)).toEqual([4, 3, 2, 1])
    })

    test('a character with no flags list is fine unless its token is stopped', () => {
        expect(characters_to_fix([pilot({ flags: undefined as unknown as string[] })])).toEqual([])
    })
})

describe('should_check_tokens', () => {
    const none = () => false
    const params = (q = '') => new URLSearchParams(q)

    test('never for a signed-out visitor', () => {
        expect(should_check_tokens(false, params('token_fix=1'), none)).toBe(false)
    })

    test('a snoozed or recently fine pilot is not checked', () => {
        expect(should_check_tokens(true, params(), (n) => n === 'token_fix_snoozed')).toBe(false)
        expect(should_check_tokens(true, params(), (n) => n === 'token_fix_ok')).toBe(false)
        expect(should_check_tokens(true, params(), none)).toBe(true)
    })

    test('coming back from a Fix checks whatever the cookies say', () => {
        expect(should_check_tokens(true, params('token_fix=1'), () => true)).toBe(true)
    })
})
