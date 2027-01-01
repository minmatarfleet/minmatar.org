import { describe, expect, it } from 'vitest'

import type { MyDualCitizen } from '@dtypes/api.minmatar.org'
import { asks_for_dual_citizen, dual_citizen_login_answer, dual_citizen_login_url } from '@helpers/dual_citizens'
import { says_dual_citizen } from '@helpers/corporations/application_form'
import { CORPORATION_APPLICATION_FORM_PREFIX } from '@helpers/corporations/corporation_application'
import { L3ARN_FORM_PREFIX } from '@helpers/corporations/l3arn_application'

const answer = (query: string) => dual_citizen_login_answer(new URLSearchParams(query))

describe('the dual citizen ask', () => {
    const flag = { flagged: true, linked: null, suggested: null, answered: false }
    const character: NonNullable<MyDualCitizen['linked']> = { character_id: 1, character_name: 'Ivo Marr', corporation_id: 2, corporation_name: 'Hollow Anvil', alliance_id: null }

    it('shows until a character is linked, and never without a flag', () => {
        expect(asks_for_dual_citizen(null)).toBe(false)
        expect(asks_for_dual_citizen({ ...flag, flagged: false })).toBe(false)
        expect(asks_for_dual_citizen(flag)).toBe(true)
        expect(asks_for_dual_citizen({ ...flag, answered: true })).toBe(true)
        expect(asks_for_dual_citizen({ ...flag, linked: character })).toBe(false)
    })

    it('logs in for a dual citizen character, and comes back to the account page', () => {
        const url = dual_citizen_login_url(false, '/account/')
        expect(url).toContain('/api/eveonline/characters/add?redirect_url=')
        expect(url).toMatch(/\/account\/.*&dual_citizen=true$/)
        expect(url).not.toContain('token_type')
    })
})

describe('what the EVE login answered', () => {
    it('names a character of ours that was refused', () => {
        expect(answer("error=dual_citizen_ours&character=Ann O'Rourke")).toEqual({ error: 'ours', character_name: "Ann O'Rourke", outcome: null })
    })

    it.each(['<b>x</b>', 'x'.repeat(38), ''])('keeps a name EVE would not allow off the page: %s', (name) => {
        expect(answer(new URLSearchParams({ error: 'dual_citizen_ours', character: name }).toString())).toMatchObject({ error: 'ours', character_name: null })
    })

    it('knows the other answers, and ignores what it does not know', () => {
        expect(answer('error=dual_citizen_main&character=Rhea Solvan')).toMatchObject({ error: 'main', character_name: 'Rhea Solvan' })
        expect(answer('error=dual_citizen_not_checked')).toMatchObject({ error: 'not_checked', character_name: null })
        expect(answer('dual_citizen=linked').outcome).toBe('linked')
        expect(answer('dual_citizen=off').outcome).toBe('off')
        expect(answer('dual_citizen=public').outcome).toBe('public')
        expect(answer('dual_citizen=hello&error=other')).toEqual({ error: null, character_name: null, outcome: null })
    })
})

describe('the question on the application', () => {
    it.each([CORPORATION_APPLICATION_FORM_PREFIX, L3ARN_FORM_PREFIX])('only yes says dual citizen (%s)', (prefix) => {
        const form = new FormData()
        expect(says_dual_citizen(form)).toBe(false)
        form.set(`${prefix}dual_citizen`, 'no')
        expect(says_dual_citizen(form)).toBe(false)
        form.set(`${prefix}dual_citizen`, 'yes')
        expect(says_dual_citizen(form)).toBe(true)
    })
})
