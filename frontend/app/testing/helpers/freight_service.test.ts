import { describe, expect, it } from 'vitest'

import { FREIGHT_DISCLAIMER_MAX_LENGTH, read_freight_service_settings } from '@helpers/freight_service'

const form = (values: Record<string, string>) => {
    const data = new FormData()
    const base = {
        corporation_id: '98705678',
        default_max_m3: '',
        default_max_collateral: '',
        default_expiration_days: '3',
        default_days_to_complete: '3',
        quote_disclaimer: '',
        ...values,
    }
    for (const [name, value] of Object.entries(base)) data.set(name, value)
    return data
}

describe('read_freight_service_settings', () => {
    it('reads a full form, empty caps as no limit', () => {
        expect(read_freight_service_settings(form({}))).toEqual({
            patch: {
                corporation_id: 98705678,
                default_max_m3: null,
                default_max_collateral: null,
                default_expiration_days: 3,
                default_days_to_complete: 3,
                quote_disclaimer: '',
            },
        })
    })

    it('reads thousands separators and ISK shorthand', () => {
        const read = read_freight_service_settings(form({ default_max_m3: '350,000', default_max_collateral: '10b' }))
        expect(read).toMatchObject({ patch: { default_max_m3: 350000, default_max_collateral: 10_000_000_000 } })
    })

    it('names the box that is not valid', () => {
        expect(read_freight_service_settings(form({ corporation_id: '0' }))).toEqual({ invalid: 'corporation_id' })
        expect(read_freight_service_settings(form({ corporation_id: 'abc' }))).toEqual({ invalid: 'corporation_id' })
        expect(read_freight_service_settings(form({ default_max_m3: 'lots' }))).toEqual({ invalid: 'default_max_m3' })
        expect(read_freight_service_settings(form({ default_max_collateral: 'lots' }))).toEqual({ invalid: 'default_max_collateral' })
        expect(read_freight_service_settings(form({ default_expiration_days: '0' }))).toEqual({ invalid: 'default_expiration_days' })
        expect(read_freight_service_settings(form({ default_days_to_complete: '366' }))).toEqual({ invalid: 'default_days_to_complete' })
    })

    it('limits the disclaimer to what the backend takes', () => {
        const ok = 'x'.repeat(FREIGHT_DISCLAIMER_MAX_LENGTH)
        expect(read_freight_service_settings(form({ quote_disclaimer: ok }))).toMatchObject({ patch: { quote_disclaimer: ok } })
        expect(read_freight_service_settings(form({ quote_disclaimer: `${ok}x` }))).toEqual({ invalid: 'quote_disclaimer' })
    })
})
