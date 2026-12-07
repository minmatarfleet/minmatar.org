import { describe, expect, it } from 'vitest'

import { read_freight_discount_code } from '@helpers/freight_discounts'
import { freight_quote_choices } from '@helpers/fetching/freights'

function form(values: Record<string, string | string[]>) {
    const data = new FormData()
    for (const [name, value] of Object.entries(values))
        for (const item of [value].flat())
            data.append(name, item)
    return data
}

const filled = { code: ' spring15 ', percent: '15%', last_day: '2027-03-31', scope: 'all' }

describe('read_freight_discount_code', () => {
    it('upper-cases the code and drops routes from an all-routes code', () => {
        expect(read_freight_discount_code(form({ ...filled, route_ids: ['3'] }))).toEqual({
            payload: { code: 'SPRING15', percent: 15, last_day: '2027-03-31', all_routes: true, route_ids: [] },
        })
    })

    it('sends the ticked routes', () => {
        expect(read_freight_discount_code(form({ ...filled, scope: 'some', route_ids: ['3', '4'] }))).toMatchObject({
            payload: { all_routes: false, route_ids: [3, 4] },
        })
    })

    it('names the first box that can’t be sent', () => {
        expect(read_freight_discount_code(form({ ...filled, code: 'NO SPACES' }))).toEqual({ invalid: 'code' })
        expect(read_freight_discount_code(form({ ...filled, percent: '0' }))).toEqual({ invalid: 'percent' })
        expect(read_freight_discount_code(form({ ...filled, percent: '12.5' }))).toEqual({ invalid: 'percent' })
        expect(read_freight_discount_code(form({ ...filled, last_day: '' }))).toEqual({ invalid: 'last_day' })
        expect(read_freight_discount_code(form({ ...filled, scope: 'some' }))).toEqual({ invalid: 'routes' })
    })
})

describe('freight_quote_choices discount code', () => {
    it('trims and upper-cases the typed code, and leaves an empty one out', () => {
        expect(freight_quote_choices((name) => name === 'discount_code' ? ' winter20 ' : null).discount_code).toBe('WINTER20')
        expect(freight_quote_choices(() => '')).not.toHaveProperty('discount_code')
    })
})
