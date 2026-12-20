import { describe, expect, test } from 'vitest'
import { csv_cell } from '@helpers/csv'

describe('csv_cell', () => {
    test.each(['=SUM(A1)', '+1+1', '-2+3', '@cmd', '\tTab', '\rReturn'])('text starting with a formula character is neutralised: %j', (text) => {
        const cell = csv_cell(text)
        expect(cell.replace(/^"/, '').startsWith("'")).toBe(true)
    })

    test('plain text, numbers and empty values are unchanged', () => {
        expect(csv_cell('Pilot')).toBe('Pilot')
        expect(csv_cell(-5)).toBe('-5')
        expect(csv_cell(12.5)).toBe('12.5')
        expect(csv_cell(null)).toBe('')
        expect(csv_cell(undefined)).toBe('')
    })

    test('quotes commas, quotes and line breaks', () => {
        expect(csv_cell('a, "b"')).toBe('"a, ""b"""')
        expect(csv_cell('=1,2')).toBe('"\'=1,2"')
    })
})
