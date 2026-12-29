import { describe, expect, it } from 'vitest'
import { ui } from '@i18n/ui'

// One word for each thing (#4134). Left: words the site no longer uses. Right: what to write.
const OLD_WORDS: [RegExp, string][] = [
    [/\blog ?out\b|\blogout\b/i, 'Sign out'],
    [/\bre-?add/i, 'Log in with EVE again'],
    [/\bskill ?sets?\b/i, 'skill plan'],
    [/\bcombatlogs?\b/i, 'combat log'],
    [/\bUTC\b/, 'EVE time'],
    [/\bYC \d/, 'YC128'],
    [/\bprimary (character|pilot)/i, 'main character'],
    [/\bsign in (with|to|through) EVE\b(?! account)/i, 'Log in with EVE'],
    [/^log in\b(?! with EVE)/i, 'Sign in'],
    [/^my\b/i, 'Your'],
]

const words = Object.entries(ui.en) as [string, string][]

describe('one word for each thing', () => {
    it.each(OLD_WORDS)('%s is written "%s"', (old_word) => {
        expect(words.filter(([, text]) => old_word.test(text)).map(([key, text]) => `${key}: ${text}`)).toEqual([])
    })

    it('names the EVE button and leaving the site one way', () => {
        expect(ui.en['voice.sign_in.button']).toBe('Log in with EVE')
        expect(ui.en['logout']).toBe('Sign out')
        expect(ui.en['account.sign_out_everywhere']).toBe('Sign out everywhere')
        expect(ui.en['fix_esi_token']).toBe(ui.en['refresh_esi_token'])
        expect(ui.en['ships.srp.page_title']).toBe('Ship Reimbursement')
    })
})
