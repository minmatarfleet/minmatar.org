import type {
    LearningManageAward,
    LearningManageCertificate,
    LearningManageCertificateWrite,
    LearningManageGuide,
    LearningManageGuideWrite,
    LearningManageOnboarding,
    LearningManageSkillImportPreview,
    LearningManageSkillPlanLink,
    LearningManageSkillset,
    LearningManageSkillsetWrite,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/learning/manage`

// The API names each guide's certificate and step; optional so an older
// backend still renders.
export type LearningManageGuideRow = LearningManageGuide & {
    certificate_slug?: string
    certificate_title?: string
    certificate_step?: number | null
    certificate_count?: number
}

export const get_manage_guides = (token: string) =>
    api_request<LearningManageGuideRow[]>(`${API_ENDPOINT}/guides`, { token })

export const save_manage_guide = (token: string, slug: string | null, body: LearningManageGuideWrite) =>
    api_request<LearningManageGuide>(`${API_ENDPOINT}/guides${slug ? `/${encodeURIComponent(slug)}` : ''}`, {
        method: slug ? 'PUT' : 'POST',
        token,
        body,
    })

export const get_manage_certificates = (token: string) =>
    api_request<LearningManageCertificate[]>(`${API_ENDPOINT}/certificates`, { token })

export const save_manage_certificate = (
    token: string,
    slug: string | null,
    body: LearningManageCertificateWrite,
) =>
    api_request<LearningManageCertificate>(
        `${API_ENDPOINT}/certificates${slug ? `/${encodeURIComponent(slug)}` : ''}`,
        { method: slug ? 'PUT' : 'POST', token, body },
    )

/** Put certificates in this order, first to last. */
export const order_manage_certificates = (token: string, slugs: string[]) =>
    api_request<LearningManageCertificate[]>(`${API_ENDPOINT}/certificates/order`, {
        method: 'POST',
        token,
        body: { slugs },
    })

export const change_manage_award = (token: string, revoke: boolean, body: LearningManageAward) =>
    api_request<unknown>(`${API_ENDPOINT}/awards${revoke ? '/revoke' : ''}`, { method: 'POST', token, body })

export const get_manage_onboarding = (token: string) =>
    api_request<LearningManageOnboarding[]>(`${API_ENDPOINT}/onboarding`, { token })

export const bump_manage_onboarding = (token: string, program_type: string) =>
    api_request<LearningManageOnboarding>(
        `${API_ENDPOINT}/onboarding/${encodeURIComponent(program_type)}/version`,
        { method: 'POST', token },
    )

export const get_manage_skillsets = (token: string) =>
    api_request<LearningManageSkillset[]>(`${API_ENDPOINT}/skillsets`, { token })

export const save_manage_skillset = (token: string, id: number | null, body: LearningManageSkillsetWrite) =>
    api_request<LearningManageSkillset>(`${API_ENDPOINT}/skillsets${id ? `/${id}` : ''}`, {
        method: id ? 'PUT' : 'POST',
        token,
        body,
    })

export const search_manage_skills = (token: string, q: string) =>
    api_request<{ name: string }[]>(`${API_ENDPOINT}/skillsets/skill-search?q=${encodeURIComponent(q)}`, { token })

// --- Skill plans: import, retire/delete, links to doctrines and fittings ---

export const preview_manage_skill_import = (token: string, text: string) =>
    api_request<LearningManageSkillImportPreview>(`${API_ENDPOINT}/skillsets/import-preview`, {
        method: 'POST',
        token,
        body: { text },
    })

export const delete_manage_skillset = (token: string, id: number) =>
    api_request<LearningManageSkillset>(`${API_ENDPOINT}/skillsets/${id}`, { method: 'DELETE', token })

export const link_manage_skillset = (
    token: string,
    id: number,
    body: { kind: 'required' | 'recommended'; doctrine_id?: number | null; fitting_id?: number | null },
) =>
    api_request<LearningManageSkillPlanLink>(`${API_ENDPOINT}/skillsets/${id}/links`, {
        method: 'POST',
        token,
        body,
    })

export const unlink_manage_skillset = (token: string, id: number, link_id: number) =>
    api_request<LearningManageSkillPlanLink>(`${API_ENDPOINT}/skillsets/${id}/links/${link_id}`, {
        method: 'DELETE',
        token,
    })

export const get_manage_doctrine_skill_plans = (token: string, doctrine_id: number) =>
    api_request<LearningManageSkillPlanLink[]>(`${API_ENDPOINT}/doctrines/${doctrine_id}/skill-plans`, { token })

export const set_manage_doctrine_skill_plans = (
    token: string,
    doctrine_id: number,
    body: { required_plan_id: number | null; recommended_plan_id: number | null },
) =>
    api_request<LearningManageSkillPlanLink[]>(`${API_ENDPOINT}/doctrines/${doctrine_id}/skill-plans`, {
        method: 'PUT',
        token,
        body,
    })
