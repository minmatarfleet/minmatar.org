/** Freight's Exports: buying ships nobody flies, to sell in Jita (docs/idle-assets.md). */
import type { AssetSaleContract, ExportOffer, ExportOfferSummary } from '@dtypes/api.minmatar.org'
import type { ContractField } from '@dtypes/layout_components'
import { eve_day_short } from '@helpers/date'
import { needed_contract_fields } from '@helpers/idle_assets'
import { counted, fill } from '@helpers/text'

type Translate = (key: any) => string

export const EXPORTS_PATH = '/market/freight/exports/'
/** What the offer starts with. */
export const OFFER_PERCENT = 85
export const OFFER_BUDGET = 2_000_000_000

export const export_offer_path = (offer_id: number): string => `${EXPORTS_PATH}${offer_id}/`

export const offer_terms = ({ is_open, percent, until }: ExportOfferSummary, t: Translate, lang: string): string =>
    fill(t(is_open ? 'exports.offer_terms' : 'exports.offer_ended'), { percent, date: eve_day_short(lang, until) })

/** "5 of 40 pilots are selling". `asked` is rounded down, so it is left out where it can't be right. */
export function selling_text({ asked, selling }: Pick<ExportOfferSummary, 'asked' | 'selling'>, t: Translate): string {
    if (!selling) return t('exports.nobody')
    if (asked < selling) return counted(t, 'exports.selling', selling)
    return fill(counted(t, 'exports.selling_of', selling), { asked })
}

/** One kind a line, as the client's Multibuy and appraisal sites read it. */
export const jita_list = ({ ships }: ExportOffer): string => ships.map(({ type_name, count }) => `${type_name} ${count}`).join('\n')

export const sale_contract_fields = ({ ships, ...contract }: AssetSaleContract, t: Translate): ContractField[] =>
    needed_contract_fields({ ...contract, items: ships }, t)
