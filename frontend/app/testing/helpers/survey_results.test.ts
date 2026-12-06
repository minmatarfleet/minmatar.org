import { expect, test } from 'vitest'
import { matrix_result_rows, ordered_options, result_bars, scale_color } from '@helpers/survey_results'

const RATING = ['1', '2', '3', '4', '5', 'N/A']

// The tribes matrix from #3409: answers arrive in first-seen order (4, 5, N/A, 3, 2) and nobody picked 1.
const tribes = {
    type: 'matrix',
    choices: RATING,
    scale_kind: 'rating',
    rows: { capitals: 'Capitals' },
    distribution: { 'capitals|4': 9, 'capitals|5': 6, 'capitals|N/A': 3, 'capitals|3': 2, 'capitals|2': 1 },
}

test('tribe ratings sort 1 to 5 then N/A, including options nobody picked', () => {
    const rows = matrix_result_rows(tribes)
    expect(rows.capitals.map((b) => b.label)).toEqual(RATING)
    expect(rows.capitals.map((b) => b.count)).toEqual([0, 1, 2, 9, 6, 3])
})

test('tribe ratings run red at 1 to green at 5 with N/A neutral', () => {
    const colors = Object.fromEntries(matrix_result_rows(tribes).capitals.map((b) => [b.label, b.color]))
    expect(colors['1']).toBe(scale_color(0))
    expect(colors['5']).toBe(scale_color(1))
    expect(colors['4']).toBe(scale_color(0.75))
    expect(colors['N/A']).toBe('var(--foreground)')
})

test('matrix options sort numerically when the question sends no choices', () => {
    const rows = matrix_result_rows({ ...tribes, choices: undefined })
    expect(rows.capitals.map((b) => b.label)).toEqual(['2', '3', '4', '5', 'N/A'])
})

test('answered options a question no longer lists come after its choices', () => {
    expect(ordered_options(['Yes', 'No'], ['No', 'Maybe', 'Yes'])).toEqual(['Yes', 'No', 'Maybe'])
})

test('diverging quantity questions keep their order and are greenest in the middle', () => {
    const bars = result_bars({
        type: 'single',
        choices: ['1', '2', '3', '4', '5'],
        scale_kind: 'diverging',
        distribution: { '5': 1, '3': 4, '1': 2 },
    })
    expect(bars.map((b) => b.label)).toEqual(['1', '2', '3', '4', '5'])
    expect(bars[2].color).toBe(scale_color(1))
    expect(bars[0].color).toBe(scale_color(0))
    expect(bars[4].color).toBe(scale_color(0))
})

test('scale questions show every point from 1 to 5', () => {
    const bars = result_bars({ type: 'scale5', distribution: { '4': 3 } })
    expect(bars.map((b) => b.label)).toEqual(['1', '2', '3', '4', '5'])
    expect(bars[3].count).toBe(3)
})
