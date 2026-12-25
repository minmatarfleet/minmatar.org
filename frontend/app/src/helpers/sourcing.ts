/** What the Sourcing tab says about parts and claims (docs/market-sourcing.md). */
import type { SourcingClaimant, SourcingMine, SourcingPosted, SourcingRecommended } from '@dtypes/api.minmatar.org'
import { eve_day_short } from '@helpers/date'
import { t_key } from '@helpers/i18n'
import { counted, fill } from '@helpers/text'
import type { useTranslations } from '@i18n/utils'

type Translate = ReturnType<typeof useTranslations>

/** Three digits: "5.10M", "38.6M", "1.16B". The dialogs use it from Alpine too. */
export const ISK_FORMAT = { notation: 'compact', minimumSignificantDigits: 3, maximumSignificantDigits: 3 } as const
export const isk = (value: number): string => value ? value.toLocaleString('en-US', ISK_FORMAT) : '0'
export const whole = (value: number): string => value.toLocaleString('en-US')

const DAY_MS = 86_400_000
export const day_after = (days: number, lang: string, now = Date.now()): string => eve_day_short(lang, now + days * DAY_MS)

/** "Spiked in 3 of 7 orders", or substituted when that happened more. */
export const why_text = (row: SourcingRecommended, t: Translate): string =>
    row.spiked >= row.substituted
        ? fill(t('sourcing.spiked_in'), { count: row.spiked, of: row.used })
        : fill(t('sourcing.substituted_in'), { count: row.substituted, of: row.used })

/** What happens next with a claim, or how it ended. */
export function claim_status(claim: SourcingMine, t: Translate, lang: string): string {
    const day = { waiting: claim.start_by, buying: claim.due_at, done: claim.closed_at }[claim.stage]
    return fill(t(t_key('sourcing.stage.', claim.stage)), { day: day ? eve_day_short(lang, day) : '' })
}

export const is_open_claim = (claim: SourcingMine): boolean => ['waiting', 'buying', 'contract_up'].includes(claim.stage)

/** What the pilot has to change on their contract; "" when nothing is wrong. */
export const claim_problem = (claim: SourcingMine, t: Translate): string =>
    claim.problem
        ? fill(t(t_key('sourcing.problem.', claim.problem)), {
            price: whole(claim.unit_price * (claim.quantity - claim.delivered)),
            count: claim.quantity - claim.delivered,
        })
        : ''

/** Whoever pays reads it: what a pilot delivered, or the date to expect something by. */
export function claimant_status(claim: SourcingClaimant, t: Translate, lang: string): string {
    if (claim.delivered)
        return fill(t('sourcing.delivered_count'), { count: claim.delivered })
    return claim.started
        ? fill(t('sourcing.due_day'), { day: eve_day_short(lang, claim.due_at) })
        : fill(t('sourcing.stage.waiting'), { day: eve_day_short(lang, claim.start_by) })
}

/** The first date something posted is due: "Due", or "Next due" when there are several. */
export function posted_due(rows: SourcingPosted[], t: Translate, lang: string): { label: string, day: string } {
    const days = [...new Set(rows.map((row) => row.due_at.slice(0, 10)))].sort()
    return { label: t(days.length > 1 ? 'sourcing.next_due' : 'sourcing.due'), day: eve_day_short(lang, `${days[0]}T00:00:00Z`) }
}

/** `item_<type id>` fields of the Post dialog. A line that was taken off isn't sent. */
export function read_posting(form: FormData): { type_id: number, quantity: number }[] {
    return [...form.entries()].flatMap(([name, value]) => {
        const type_id = /^item_(\d+)$/.exec(name)?.[1]
        const quantity = Number(value)
        return type_id && Number.isInteger(quantity) && quantity > 0 ? [{ type_id: Number(type_id), quantity }] : []
    })
}

export const items_text = (count: number, t: Translate): string => counted(t, 'sourcing.post_items', count)
