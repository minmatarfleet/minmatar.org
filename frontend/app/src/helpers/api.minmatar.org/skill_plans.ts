import type { DoctrineSkillPlans, SkillPlanFittingStatus } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/learning/skill-plans`

/** The signed-in pilot's characters against a doctrine's skill plans and fits. */
export const get_my_doctrine_skill_plans = (token: string, doctrine_id: number, signal?: AbortSignal) =>
    api_request<DoctrineSkillPlans>(`${API_ENDPOINT}/doctrines/${doctrine_id}`, { token, signal })

/** The signed-in pilot's characters against one fitting and its skill plan. */
export const get_my_fitting_skill_plan = (token: string, fitting_id: number) =>
    api_request<SkillPlanFittingStatus>(`${API_ENDPOINT}/fittings/${fitting_id}`, { token })
