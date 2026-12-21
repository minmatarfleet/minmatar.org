import { describe, expect, it } from 'vitest'

import type { StructureTaxChange } from '@dtypes/api.minmatar.org'
import { useTranslations } from '@i18n/utils'
import { parse_tax_form, tax_change_text, tax_input_value } from '@helpers/structure_taxes'

const t = useTranslations('en')

function form(values: Record<string, string>) {
    const data = new FormData()
    Object.entries(values).forEach(([key, value]) => data.set(key, value))
    return data
}

describe('parse_tax_form', () => {
    it('turns percentages into the fractions the API stores', () => {
        const { body, bad, empty } = parse_tax_form(form({
            facility_tax: '0.25', reprocessing_tax: '1.1', system_cost_bonus: '50', note: ' saw it in game ',
        }))
        expect(body).toEqual({ facility_tax: 0.0025, reprocessing_tax: 0.011, system_cost_bonus: -0.5, note: 'saw it in game' })
        expect(bad).toBeNull()
        expect(empty).toBe(false)
    })

    it('leaves out empty boxes, and says when all are', () => {
        expect(parse_tax_form(form({ facility_tax: '1', reprocessing_tax: ' ' })).body).toEqual({ facility_tax: 0.01, note: '' })
        expect(parse_tax_form(form({ note: 'nothing else' })).empty).toBe(true)
    })

    it('takes zero as a value, for the discount too', () => {
        const { body, empty } = parse_tax_form(form({ facility_tax: '0', system_cost_bonus: '0' }))
        expect(empty).toBe(false)
        expect(body.facility_tax).toBe(0)
        expect(Object.is(body.system_cost_bonus, 0)).toBe(true)
    })

    it('reads a decimal comma and a percent sign', () => {
        expect(parse_tax_form(form({ facility_tax: '1,5 %' })).body.facility_tax).toBe(0.015)
    })

    it.each(['-1', '100.1', 'lots', 'Infinity'])('names the box when it holds %s', (value) => {
        expect(parse_tax_form(form({ facility_tax: '1', reprocessing_tax: value })).bad).toBe('reprocessing_tax')
    })
})

describe('tax_input_value', () => {
    const detail = { facility_tax: 0.0025, reprocessing_tax: null, index_discount: -0.5 }

    it('shows percentages, a positive discount, and nothing for a tax nobody set', () => {
        expect(tax_input_value(detail, 'facility_tax')).toBe('0.25')
        expect(tax_input_value(detail, 'reprocessing_tax')).toBe('')
        expect(tax_input_value(detail, 'system_cost_bonus')).toBe('50')
        expect(tax_input_value({ ...detail, index_discount: 0 }, 'system_cost_bonus')).toBe('0')
    })
})

describe('tax_change_text', () => {
    it('names the tax and both values', () => {
        const change: StructureTaxChange = { field: 'reprocessing_tax', current: null, proposed: 0.0125 }
        expect(tax_change_text(t, change, 'Huola')).toBe('Reprocessing tax: Not set → 1.25%')
    })

    it('says that the discount covers the whole system', () => {
        const change: StructureTaxChange = { field: 'system_cost_bonus', current: 0, proposed: -0.5 }
        expect(tax_change_text(t, change, 'Huola')).toBe('Faction warfare discount in all of Huola: 0% → 50%')
    })
})
