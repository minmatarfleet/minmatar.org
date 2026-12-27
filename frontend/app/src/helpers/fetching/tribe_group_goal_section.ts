/**
 * The Monthly goal section of a Mining group's Settings tab, rendered by
 * `tribe_group_settings_component?section=goal`:
 *   GET                        this month's and next month's goal
 *   POST ?month=YYYY-MM        confirm or change that month's goal
 */
import { get_mining_goals, put_mining_goal } from '@helpers/api.minmatar.org/tribes'
import { goal_from_millions } from '@helpers/mining_goal'
import type { MiningGoals } from '@dtypes/api.minmatar.org'

export interface GoalSection {
    data:        MiningGoals | null
    status:      { kind: 'success' | 'error', message: string } | null
    error:       any
    /** A save without a month: the partial returns 400. */
    bad_request: boolean
}

export async function goal_section(
    auth_token: string,
    group_id: number,
    request: Request,
    params: URLSearchParams,
    t: (key: any) => string,
): Promise<GoalSection> {
    let status: GoalSection['status'] = null
    try {
        if (request.method === 'POST') {
            const month = params.get('month') ?? ''
            if (!/^\d{4}-\d{2}$/.test(month))
                return { data: null, status: null, error: null, bad_request: true }
            const m3 = goal_from_millions((await request.formData()).get('goal'))
            if (m3 === null) {
                status = { kind: 'error', message: t('tribes.settings.goal.invalid') }
            } else {
                const error = await put_mining_goal(auth_token, group_id, month, m3)
                status = error
                    ? { kind: 'error', message: t('tribes.settings.error').replace('{error}', error) }
                    : { kind: 'success', message: t('tribes.settings.saved') }
            }
        }
        const data = await get_mining_goals(auth_token, group_id)
        return { data, status, error: null, bad_request: false }
    } catch (error) {
        return { data: null, status, error, bad_request: false }
    }
}
