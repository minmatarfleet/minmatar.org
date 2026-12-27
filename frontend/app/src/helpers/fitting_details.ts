import type { FittingChanges, FittingCheck, FittingSkillPlan, FittingSupplyPlace, HullPilot } from '@dtypes/api.minmatar.org'
import type { ApiToken } from '@helpers/api.minmatar.org/client'
import type { useTranslations } from '@i18n/utils'
import { strip_markdown } from '@helpers/string'
import { get_fitting_changes, get_fitting_check, get_fitting_pilots, get_fitting_skill_plan, get_fitting_supply } from '@helpers/api.minmatar.org/ships'

/** Everything an opened fit answers besides its modules. A part that failed is null and the fit still opens. */
export interface FittingDetails {
    check:          FittingCheck | null
    check_error:    Error | null
    supply:         FittingSupplyPlace[]
    /** Null when the viewer may not see them (signed out, or not in the alliance). */
    pilots:         HullPilot[] | null
    plan:           FittingSkillPlan | null
    /** Null when it never changed. */
    history:        FittingChanges | null
}

const TIMEOUT_MS = 4000

export async function load_fitting_details(fitting_id:number, token:ApiToken):Promise<FittingDetails> {
    const signal = () => AbortSignal.timeout(TIMEOUT_MS)
    const [check, supply, pilots, plan, history] = await Promise.allSettled([
        get_fitting_check(fitting_id, token, undefined, signal()),
        get_fitting_supply(fitting_id, token, signal()),
        token ? get_fitting_pilots(fitting_id, token, signal()) : null,
        get_fitting_skill_plan(fitting_id, token, undefined, signal()),
        load_fitting_history(fitting_id),
    ])
    const value = <T>(result:PromiseSettledResult<T>) => result.status === 'fulfilled' ? result.value : null
    return {
        check: value(check),
        check_error: check.status === 'rejected' ? check.reason as Error : null,
        supply: value(supply) ?? [],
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

export interface FittingResource {
    /** Where the used part ends and where the bar ends, in percent. */
    fill:   number
    /** What is missing, or 0. */
    over:   number
}

/** CPU or power grid as a bar: when it is over, the bar is what the fit needs and `fill` is what the ship has. */
export function fitting_resource(used:number, output:number):FittingResource {
    const over = Math.max(0, Math.round((used - output) * 10) / 10)
    const [part, whole] = over > 0 ? [output, used] : [used, output]
    return { fill: whole > 0 ? Math.min(100, (part / whole) * 100) : 0, over }
}

/** `fits`, `over` (CPU, power grid or slots) or only `skills` missing. */
export function fitting_verdict(check:FittingCheck):'fits' | 'over' | 'skills' {
    if (check.fits) return 'fits'
    const over = fitting_resource(check.cpu_used, check.cpu_output).over + fitting_resource(check.power_used, check.power_output).over
    return !check.can_use && over === 0 ? 'skills' : 'over'
}

/** Training time in whole days, rounded up. */
export function training_time(days:number, t:ReturnType<typeof useTranslations>):string {
    if (days < 1) return t('fitting_view.under_a_day')
    const whole = Math.ceil(days)
    return whole === 1 ? t('fitting_view.one_day') : t('fitting_view.days').replace('{days}', String(whole))
}

const LEAD_LENGTH = 180

/** A description as one line for the header, or as the guide text (`long`) when it is more than that. */
export async function fitting_lead(description:string | null | undefined):Promise<{ short:string, long:string }> {
    const text = (description ?? '').trim()
    const plain = (await strip_markdown(text)).trim()
    return (plain || !text) && plain.length <= LEAD_LENGTH && !/\n/.test(text) ? { short: plain, long: '' } : { short: '', long: text }
}
