import { describe, expect, it } from 'vitest'
import { format_standing, standing_tone } from '@helpers/standings'

describe('Minmatar standings', () => {
    it('is red below 0, yellow at 0 and green above', () => {
        expect(standing_tone(-0.01)).toBe('danger')
        expect(standing_tone(0)).toBe('warning')
        expect(standing_tone(0.004)).toBe('warning')
        expect(standing_tone(0.01)).toBe('success')
    })

    it('reads like the EVE client, with a sign', () => {
        expect(format_standing(2.5)).toBe('+2.50')
        expect(format_standing(-1.234)).toBe('-1.23')
        expect(format_standing(0)).toBe('0.00')
        expect(format_standing(null)).toBe('—')
    })
})
