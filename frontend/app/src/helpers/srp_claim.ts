/**
 * What the SRP claim screens say and where they open: the pilot's losses on a
 * fleet and on the SRP page, the claim dialog and the SRP team's list.
 */
import { failed_toast, type ToastMessage } from '@helpers/toast'
import type { TranslationKey } from '@helpers/i18n'
import type { FleetSrpLoss, KillmailResolve, SRP, SrpFitCheck } from '@dtypes/api.minmatar.org'
import { eve_clock, eve_day_short } from '@helpers/date'
import { query_string } from '@helpers/string'

type Translate = (key:TranslationKey) => string
type TranslatePath = (path:string) => string

/** A loss on the SRP page also says which fleet it was. */
export type SrpLoss = FleetSrpLoss & { fleet_id?: number, fleet_objective?: string }

/** Sent once a claim is saved; every list of the pilot's losses loads again on it. */
export const SRP_CLAIMED = 'srp-claimed'
/** Sent once the SRP team's decision is saved; the dialog closes on it. */
export const SRP_DECIDED = 'srp-decided'
export const LOSSES_ID = 'srp-losses'

const HOUR = 60 * 60 * 1000
const DAY = 24 * HOUR

export const killmail_link = (killmail_id:number) => `https://zkillboard.com/kill/${killmail_id}/`

/** The claim dialog: pick a loss, paste a link, or the form for one killmail. */
export const claim_url = (translatePath:TranslatePath, params:{ fleet_id?: number, killmail_id?: number, view?: 'link' } = {}) => {
    const query = query_string(Object.fromEntries(Object.entries(params).filter(([ , value ]) => value !== undefined)))
    return `${translatePath('/partials/srp_claim_component/')}${query ? `?${query}` : ''}`
}

export const losses_url = (translatePath:TranslatePath, fleet_id?:number) =>
    `${translatePath('/partials/srp_losses_component/')}${fleet_id ? `?fleet_id=${fleet_id}` : ''}`

type Payment = Pick<SRP, 'status'> & Partial<Pick<SRP, 'approved_at' | 'approved_by_name' | 'paid_at' | 'paid_by_name'>>

/** "Paid by Ayla Ren, 21 Dec"; without the name for anyone the API doesn't tell. Null while it isn't paid. */
export function paid_text(t:Translate, lang:string, { paid_at, paid_by_name }:Payment):string | null {
    if (!paid_at)
        return null
    return t(paid_by_name ? 'srp.fleet_review.paid_by' : 'srp.fleet_review.paid_on')
        .replace('{name}', () => paid_by_name ?? '')
        .replace('{date}', eve_day_short(lang, paid_at))
}

/** "Approved by Ayla Ren, 21 Dec", with what we know of it. Null while it isn't approved. */
export function approved_text(t:Translate, lang:string, { status, approved_at, approved_by_name }:Payment):string | null {
    if (status !== 'approved')
        return null
    if (!approved_at)
        return t('srp.fleet_review.status_approved')
    return t(approved_by_name ? 'srp.fleet_review.approved_by' : 'srp.fleet_review.approved_on')
        .replace('{name}', () => approved_by_name ?? '')
        .replace('{date}', eve_day_short(lang, approved_at))
}

/** Approved before we kept who approved and who paid: it may well be paid. */
export const payment_unknown = ({ status, approved_by_name, paid_at }:Payment) => status === 'approved' && !approved_by_name && !paid_at

export const is_available = (loss:SrpLoss) => loss.status === 'available'

/** "Expires in 7 days.", counting part of a day as one until the last day. */
export function expires_text(t:Translate, expires_at:string, now:number = Date.now()):string {
    const left = new Date(expires_at).getTime() - now
    if (left <= 0) return t('srp.loss.expired')
    const days = left > DAY
    const count = Math.ceil(left / (days ? DAY : HOUR))
    const key = days ? 'srp.loss.expires_days' : count === 1 ? 'srp.loss.expires_hour' : 'srp.loss.expires_hours'
    return t(key).replace('{count}', String(count))
}

/** Where a loss stands, in one line. */
export function loss_text(t:Translate, lang:string, loss:SrpLoss):string {
    switch (loss.status) {
        case 'available':
            return `${loss.fleet_objective ? `${loss.fleet_objective.replace(/[.\s]+$/, '')}.` : t('srp.loss.available')} ${loss.expires_at ? expires_text(t, loss.expires_at) : ''}`.trim()
        case 'pending':
            return t('srp.loss.pending')
        case 'approved':
            return loss.decided_at ? t('srp.loss.paid_on').replace('{date}', eve_day_short(lang, loss.decided_at)) : t('srp.loss.paid')
        case 'rejected':
            return loss.reason ? t('srp.loss.rejected_reason').replace('{reason}', () => loss.reason ?? '') : t('srp.loss.rejected')
        case 'expired':
            return t('srp.loss.expired')
        default:
            return t('srp.loss.not_covered')
    }
}

/** "You lost a Guardian", "You lost an Eagle". */
export const lost_title = (t:Translate, ship_name:string) =>
    t(/^[aeiou]/i.test(ship_name) ? 'srp.loss.you_lost_an' : 'srp.loss.you_lost_a').replace('{ship}', ship_name)

/** "19:48 EVE, Amamake" */
export const lost_at_text = (t:Translate, killmail_time:string, solar_system_name:string) =>
    [t('srp.claim.at_eve').replace('{time}', eve_clock(killmail_time)), solar_system_name].filter(Boolean).join(', ')

const count_modules = (modules:SrpFitCheck['missing']) => modules.reduce((sum, { quantity }) => sum + quantity, 0)

/** "One module is different", "3 modules are different". */
export function fit_text(t:Translate, check:SrpFitCheck, ship_name:string):string {
    if (check.status === 'match') return t('srp.check.fleet_fit')
    if (check.status === 'not_listed') return t('srp.check.not_listed').replace('{ship}', ship_name)
    const count = Math.max(count_modules(check.missing), count_modules(check.extra))
    return count === 1 ? t('srp.check.one_module') : t('srp.check.modules').replace('{count}', String(count))
}

/** The modules that differ, side by side: what the fleet asked for and what was fitted. */
export const module_pairs = ({ missing, extra }:SrpFitCheck) =>
    Array.from({ length: Math.max(missing.length, extra.length) }, (_, index) => ({ asked: missing[index], flown: extra[index] }))

/** Why this killmail can't be claimed; null when it can. */
export function claim_blocked(t:Translate, killmail:KillmailResolve):string | null {
    if (killmail.filed) return t('srp.claim.already_submitted')
    if (!killmail.amount) return t('srp.loss.not_covered')
    if (killmail.expired) return t('srp.loss.expired')
    return killmail.fleet_check?.problem ?? null
}

/** A claim as a row of the pilot's losses. */
export const claim_as_loss = (claim:SRP):SrpLoss => ({
    killmail_id: claim.killmail_id,
    killmail_time: claim.killmail_time ?? null,
    character_id: claim.character_id,
    character_name: claim.character_name,
    ship_type_id: claim.ship_type_id,
    ship_name: claim.ship_name,
    solar_system_name: claim.solar_system_name ?? '',
    amount: claim.amount,
    filed: true,
    status: claim.status,
    reason: claim.denial_reason ?? '',
    decided_at: claim.denied_at ?? null,
    expires_at: null,
})

/** What the API answers when the loss is on a character the account doesn't have. */
const NOT_YOUR_CHARACTER = 'Character does not belong to user'

/** An error from the claim API in words the pilot can act on. */
export function claim_error(t:Translate, error:unknown):string {
    const message = error instanceof Error ? error.message : String(error)
    return message.includes(NOT_YOUR_CHARACTER) ? t('srp.claim.not_your_character') : message
}

/**
 * The toast for a decision on a claim. `mail_failed`: it is saved, but the pilot's EVE mail didn't go, so the reviewer
 * doesn't think they were told. `error`: it isn't saved.
 */
export function decision_toast(t: (key: TranslationKey) => string, status: string, { name, mail_failed = false, error }: { name?: string, mail_failed?: boolean, error?: unknown }): ToastMessage {
    const [done, failed]: [TranslationKey, TranslationKey] = status === 'approved' ? ['srp.toast.approved', 'srp.toast.not_approved']
        : status === 'withdrawn' ? ['srp.toast.withdrawn', 'srp.toast.not_withdrawn']
        : ['srp.toast.rejected', 'srp.toast.not_rejected']
    if (error) return failed_toast(t, t(failed), error)
    if (!mail_failed) return { text: t(done) }
    return { text: t('srp.toast.not_told').replace('{decision}', () => t(done)).replace('{name}', () => name ?? t('srp.toast.the_pilot')), tone: 'failed' }
}

/** Only when it failed: once saved, the open claim says who paid it where the button was. */
export const payment_failed_toast = (t: (key: TranslationKey) => string, error: unknown): ToastMessage =>
    failed_toast(t, t('srp.toast.payment_failed'), error)
