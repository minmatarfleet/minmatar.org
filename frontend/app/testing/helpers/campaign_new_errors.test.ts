import { describe, expect, test } from 'vitest'

import { campaign_new_error_field } from '@helpers/campaign_manage'

describe('campaign_new_error_field', () => {
    test('an end before the start shows under the date fields (TRB-7)', () => {
        expect(campaign_new_error_field('The end must be after the start.')).toBe('dates')
    })

    test('an older backend naming end_at still lands under the dates', () => {
        expect(campaign_new_error_field('end_at must be after start_at')).toBe('dates')
    })

    test('warzone and slug refusals keep their fields', () => {
        expect(campaign_new_error_field('Pick at least one warzone system.')).toBe('systems')
        expect(campaign_new_error_field('slug huola is already taken')).toBe('slug')
        expect(campaign_new_error_field('Something else went wrong.')).toBe('form')
    })
})
