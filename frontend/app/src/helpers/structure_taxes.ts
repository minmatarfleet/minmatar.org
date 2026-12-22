import type { StructureLocationDetail, StructureTaxChange, StructureTaxRequestBody } from '@dtypes/api.minmatar.org'
import { t_key } from '@helpers/i18n'
import type { useTranslations } from '@i18n/utils'
import { percent } from '@helpers/structure_locations'

type Translate = ReturnType<typeof useTranslations>
export type TaxField = StructureTaxChange['field']

/** The API's fields, in form order. The faction warfare one is a discount on
 *  the form (50) and a change to the cost index in the API (-0.5). */
export const TAX_FIELDS: TaxField[] = ['facility_tax', 'reprocessing_tax', 'system_cost_bonus']

/** What a field's box starts with, in percent. Empty when nobody has set it. */
export function tax_input_value(
    detail: Pick<StructureLocationDetail, 'facility_tax' | 'reprocessing_tax' | 'index_discount'>,
    field: TaxField,
) {
    const value = field === 'system_cost_bonus' ? Math.max(0, -detail.index_discount) : detail[field]
    return value === null ? '' : String(+(value * 100).toFixed(4))
}

/** The form as an API body. Empty boxes are left out, and so are boxes still
 *  holding what the page put there (`was_<field>`): the site's value may have
 *  changed since. `bad` names the first box that isn't a percentage. */
export function parse_tax_form(form: FormData): { body: StructureTaxRequestBody, bad: TaxField | null, empty: boolean } {
    const body: StructureTaxRequestBody = { note: String(form.get('note') ?? '').trim().slice(0, 255) }
    let empty = true
    for (const field of TAX_FIELDS) {
        const text = String(form.get(field) ?? '').trim().replace(',', '.').replace(/\s*%$/, '')
        if (!text || text === form.get(`was_${field}`)) continue
        const value = Number(text)
        if (!Number.isFinite(value) || value < 0 || value > 100)
            return { body, bad: field, empty: false }
        const fraction = +(value / 100).toFixed(6)
        // Not -0: it reads as a change from 0.
        body[field] = field === 'system_cost_bonus' && fraction > 0 ? -fraction : fraction
        empty = false
    }
    return { body, bad: null, empty }
}

/** "Reprocessing tax: Not set → 1%", for the approval queue. */
export function tax_change_text(t: Translate, change: StructureTaxChange, system: string) {
    const discount = change.field === 'system_cost_bonus'
    // Four decimals: a manager approves the number they see.
    const shown = (value: number | null) => percent(value !== null && discount && value !== 0 ? -value : value, 4) ?? t('structures.tax.not_set')
    return t(discount ? 'structures.tax.change_system' : 'structures.tax.change')
        .replace('~FIELD', t(t_key('structures.tax.', change.field)))
        .replace('~SYSTEM', system)
        .replace('~FROM', shown(change.current))
        .replace('~TO', shown(change.proposed))
}
