import { expect, test } from 'vitest'
import { option_color, ordered_options, rating_color } from '@helpers/survey_results'

test('options come in the order the survey asked them, then any other answer', () => {
    expect(ordered_options(['1', '2', '3', '4', '5', 'N/A'], ['4', '5', 'N/A', '3', '2'])).toEqual(['1', '2', '3', '4', '5', 'N/A'])
    expect(ordered_options(['Yes', 'No'], ['No', 'Other'])).toEqual(['Yes', 'No', 'Other'])
})

test('with no asked options, numbers ascend and N/A goes last', () => {
    expect(ordered_options(undefined, ['4', 'N/A', 'x', '10', '2'])).toEqual(['2', '4', '10', 'x', 'N/A'])
})

test('a rating runs from red to green, in option order', () => {
    const options = ['1', '2', '3', '4', '5', 'N/A']
    expect(option_color(options, '1')).toBe(rating_color(0))
    expect(option_color(options, '5')).toBe(rating_color(1))
    expect(option_color(options, 'N/A')).toBe('var(--faded)')
    expect(rating_color(0)).toBe('color-mix(in srgb, var(--fleet-yellow) 0%, var(--fleet-red))')
    expect(rating_color(0.5)).toBe('color-mix(in srgb, var(--fleet-yellow) 100%, var(--fleet-red))')
})

test('a diverging scale is greenest in the middle', () => {
    const options = ['Too little', 'About right', 'Too much']
    expect(option_color(options, 'About right', 'diverging')).toBe(rating_color(1))
    expect(option_color(options, 'Too little', 'diverging')).toBe(rating_color(0))
})

test('a question with no scale draws every option yellow', () => {
    expect(option_color(['Yes', 'No'], 'No', '')).toBe('var(--fleet-yellow)')
})
