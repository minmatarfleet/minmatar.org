import type { FittingChanges, FittingCheck, FittingSkillPlan, FittingSupplyPlace, HullPilot, SkillPlanTier } from '@dtypes/api.minmatar.org'
import type { ApiToken } from '@helpers/api.minmatar.org/client'
import type { useTranslations } from '@i18n/utils'
import { marked } from 'marked'
import { get_my_fitting_skill_plan } from '@helpers/api.minmatar.org/skill_plans'
import { sanitize_html } from '@helpers/safe_html'
import { get_fitting_changes, get_fitting_check, get_fitting_pilots, get_fitting_skill_plan, get_fitting_supply } from '@helpers/api.minmatar.org/ships'

/** Everything an opened fit answers besides its modules. A part that failed is null and the fit still opens. */
export interface FittingDetails {
    check:          FittingCheck | null
    check_error:    Error | null
    supply:         FittingSupplyPlace[]
    /** What SRP pays this pilot for it, or 0. */
    srp_amount:     number
    /** Null when the viewer may not see them (signed out, or not in the alliance). */
    pilots:         HullPilot[] | null
    plan:           FittingSkillPlan | null
    /** Null when it never changed. */
    history:        FittingChanges | null
}

const TIMEOUT_MS = 4000

export async function load_fitting_details(fitting_id:number, token:ApiToken):Promise<FittingDetails> {
    const signal = () => AbortSignal.timeout(TIMEOUT_MS)
    const [check, supply, pilots, plan, history, mine] = await Promise.allSettled([
        get_fitting_check(fitting_id, token, undefined, signal()),
        get_fitting_supply(fitting_id, token, signal()),
        token ? get_fitting_pilots(fitting_id, token, signal()) : null,
        get_fitting_skill_plan(fitting_id, token, undefined, signal()),
        load_fitting_history(fitting_id),
        token ? get_my_fitting_skill_plan(token, fitting_id, signal()) : null,
    ])
    const value = <T>(result:PromiseSettledResult<T>) => result.status === 'fulfilled' ? result.value : null
    return {
        check: value(check),
        check_error: check.status === 'rejected' ? check.reason as Error : null,
        supply: value(supply) ?? [],
        srp_amount: value(mine)?.srp_amount ?? 0,
        pilots: value(pilots),
        plan: value(plan),
        history: value(history),
    }
}

/** What changed in the fit, or null when nothing did or it can't be read: the fit opens without it. */
export async function load_fitting_history(fitting_id:number):Promise<FittingChanges | null> {
    try {
        const history = await get_fitting_changes(fitting_id, AbortSignal.timeout(TIMEOUT_MS))
        return history.changes.length > 0 ? history : null
    } catch (error) {
        console.log(`History failed for fitting ${fitting_id}: ${error.message}`)
        return null
    }
}

/** What the fit is over by, or 0 for each: "16.5" CPU. */
export function fitting_over(check:FittingCheck):{ cpu:number, power:number } {
    const over = (used:number, output:number) => Math.max(0, Math.round((used - output) * 10) / 10)
    return { cpu: over(check.cpu_used, check.cpu_output), power: over(check.power_used, check.power_output) }
}

/** Everything the plan has to say: `optimal` holds only the steps after `minimum`. */
export function whole_plan({ minimum, optimal }:{ minimum:SkillPlanTier, optimal:SkillPlanTier }):SkillPlanTier {
    const further = new Map(optimal.skills.map((skill) => [skill.skill_id, skill.level]))
    const known = new Set(minimum.skills.map(({ skill_id }) => skill_id))
    return {
        skills: [
            ...minimum.skills.map((skill) => ({ ...skill, level: Math.max(skill.level, further.get(skill.skill_id) ?? 0) })),
            ...optimal.skills.filter(({ skill_id }) => !known.has(skill_id)),
        ],
        sp: minimum.sp + optimal.sp,
        days: minimum.days + optimal.days,
        eve_text: [minimum.eve_text, optimal.eve_text].map((text) => text.trim()).filter(Boolean).join('\n'),
    }
}

export interface FittingPrice {
    price:  number
    count:  number
    place:  string
}

/** The cheapest whole fit at each place that has one, contracts and market orders together. */
export function fitting_prices(supply:FittingSupplyPlace[]):FittingPrice[] {
    return supply.flatMap(({ name, for_sale, lowest_price, market }) => {
        const count = for_sale + (market?.for_sale ?? 0)
        const prices = [for_sale > 0 && lowest_price, market && market.for_sale > 0 && market.lowest_price].filter((price):price is number => Boolean(price))
        return count > 0 && prices.length > 0 ? [{ price: Math.min(...prices), count, place: name }] : []
    })
}

/** Training time in whole days, rounded up. */
export function training_time(days:number, t:ReturnType<typeof useTranslations>):string {
    if (days < 1) return t('fitting_view.under_a_day')
    const whole = Math.ceil(days)
    return whole === 1 ? t('fitting_view.one_day') : t('fitting_view.days').replace('{days}', String(whole))
}

/** A description as HTML: its first paragraph, and the rest behind "Read more". */
export function fitting_description(description:string | null | undefined):{ first:string, rest:string } {
    const [first = '', ...rest] = (description ?? '').trim().split(/\r?\n[ \t]*\r?\n/)
    const html = (text:string) => text.trim() ? sanitize_html(marked.parse(text) as string) : ''
    return { first: html(first), rest: html(rest.join('\n\n')) }
}
