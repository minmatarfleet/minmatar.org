import { describe, expect, test } from 'vitest'
import { include_was_chosen, remember_include_script } from '@helpers/campaign_include'

describe('campaign include', () => {
    test('a link alone (no cookie) includes nothing', () => {
        expect(include_was_chosen(undefined, 42)).toBe(false)
        expect(include_was_chosen('', 42)).toBe(false)
    })

    test('the cookie must name the same character', () => {
        expect(include_was_chosen('42', 42)).toBe(true)
        expect(include_was_chosen('41', 42)).toBe(false)
        expect(include_was_chosen('42', NaN)).toBe(false)
        expect(include_was_chosen('0', 0)).toBe(false)
    })

    test('the click script writes only a numeric id', () => {
        const script = remember_include_script(42)
        expect(script).toContain('campaign_include=42;')
        expect(remember_include_script('7; path=/x' as unknown as number)).toContain('campaign_include=NaN;')
    })
})
