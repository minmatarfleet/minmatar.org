import { describe, expect, test } from 'vitest'
import { sign_in_error_message } from '@helpers/i18n'

const t = ((key: string) => ({
    code_hint: 'Quote error ID CODE',
    exchange_token_failed: 'Error during Discord login',
    DENIED: 'Access denied',
    LOGIN_STATE: 'Start the sign-in again.',
} as Record<string, string>)[key]) as any

describe('sign_in_error_message', () => {
    test('a translated code shows its message', () => {
        expect(sign_in_error_message(t, 'DENIED', 'abc-1')).toBe('Access denied. Quote error ID abc-1')
    })

    test('a message ending in a full stop gets no second one', () => {
        expect(sign_in_error_message(t, 'LOGIN_STATE', null)).toBe('Start the sign-in again. Quote error ID ---')
    })

    test('an untranslated plain code is shown as the code', () => {
        expect(sign_in_error_message(t, 'EXCHG_CODE', 'abc-1')).toBe('EXCHG_CODE. Quote error ID abc-1')
    })

    test('markup in the code or the id never reaches the message', () => {
        const payload = '<img src=x onerror=alert(1)>'
        for (const message of [sign_in_error_message(t, payload, null), sign_in_error_message(t, 'DENIED', payload)]) {
            expect(message).not.toMatch(/onerror|<|>/)
        }
        expect(sign_in_error_message(t, payload, null)).toBe('Error during Discord login. Quote error ID ---')
        expect(sign_in_error_message(t, 'DENIED', payload)).toBe('Access denied. Quote error ID ---')
    })
})
