import type { SkillPlanFittingStatus } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/learning/skill-plans`

/** The signed-in pilot's characters against one fitting and its skill plan. */
export const get_my_fitting_skill_plan = (token: string, fitting_id: number, signal?: AbortSignal) =>
    api_request<SkillPlanFittingStatus>(`${API_ENDPOINT}/fittings/${fitting_id}`, { token, signal })
