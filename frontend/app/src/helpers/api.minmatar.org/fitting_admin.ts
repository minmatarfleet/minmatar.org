import type {
    Doctrine,
    DoctrineAdminBody,
    DoctrineChangePreview,
    DoctrineProposalBody,
    FittingAdmin,
    FittingAdminBody,
    HistoryVersion,
    RefitProposalBody,
    RetiredItem,
    SkillOverridesBody,
    SubstitutionProposalBody,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_URL = import.meta.env.API_URL

export type CatalogKind = 'fittings' | 'doctrines'

const post = <T>(token:string, path:string, body:unknown, error:string) =>
    api_request<T>(`${API_URL}/api/${path}`, { method: 'POST', token, body: body ?? {}, error })

// Fitting administration (fittings.admin)
export const get_admin_fitting = (token:string, id:number) =>
    api_request<FittingAdmin>(`${API_URL}/api/fittings/${id}/admin`, { token, error: 'Error fetching fitting' })
export const create_fitting = (token:string, body:FittingAdminBody) =>
    post<FittingAdmin>(token, 'fittings/admin', body, 'Error creating fitting')
export const update_fitting = (token:string, id:number, body:FittingAdminBody) =>
    api_request<FittingAdmin>(`${API_URL}/api/fittings/${id}/admin`, { method: 'PUT', token, body, error: 'Error saving fitting' })
export const set_skill_overrides = (token:string, id:number, body:SkillOverridesBody) =>
    api_request<FittingAdmin>(`${API_URL}/api/fittings/${id}/skill-overrides`, { method: 'PUT', token, body, error: 'Error saving skill overrides' })

// Retire and restore, for either catalog
export const retire_item = (token:string, kind:CatalogKind, id:number) =>
    post<{ name: string }>(token, `${kind}/${id}/admin/retire`, {}, 'Error retiring')
export const restore_item = (token:string, kind:CatalogKind, id:number) =>
    post<{ name: string }>(token, `${kind}/${id}/admin/restore`, {}, 'Error restoring')
export const get_retired = (token:string, kind:CatalogKind) =>
    api_request<RetiredItem[]>(`${API_URL}/api/${kind}/admin/retired`, { token, error: 'Error fetching retired items' })

// Doctrine administration
export const create_doctrine = (token:string, body:DoctrineAdminBody) =>
    post<Doctrine>(token, 'doctrines/admin', body, 'Error creating doctrine')
export const update_doctrine = (token:string, id:number, body:DoctrineAdminBody) =>
    api_request<Doctrine>(`${API_URL}/api/doctrines/${id}/admin`, { method: 'PUT', token, body, error: 'Error saving doctrine' })
export const set_protection = (token:string, id:number, type:string) =>
    post<Doctrine>(token, `doctrines/${id}/admin/protection`, { type }, 'Error setting protection level')

// History and restore
export const get_history = (token:string, kind:CatalogKind, id:number, before?:number) =>
    api_request<HistoryVersion[]>(`${API_URL}/api/${kind}/${id}/history${before ? `?before=${before}` : ''}`, { token, error: 'Error fetching history' })
export const restore_version = (token:string, kind:CatalogKind, id:number, history_id:number) =>
    post<DoctrineChangePreview>(token, `${kind}/${id}/history/${history_id}/restore`, {}, 'Error restoring version')

// Proposals
export const propose_retire = (token:string, kind:CatalogKind, id:number, note:string) =>
    post<DoctrineChangePreview>(token, `${kind}/${id}/retire-proposals`, { note }, 'Error proposing retirement')
export const propose_refit = (token:string, id:number, body:RefitProposalBody) =>
    post<DoctrineChangePreview>(token, `fittings/${id}/refit-proposals`, body, 'Error proposing refit')
export const propose_substitution = (token:string, id:number, body:SubstitutionProposalBody) =>
    post<DoctrineChangePreview>(token, `fittings/${id}/substitution-proposals`, body, 'Error proposing substitution')
export const propose_doctrine = (token:string, body:DoctrineProposalBody) =>
    post<DoctrineChangePreview>(token, 'doctrines/proposals', body, 'Error proposing doctrine')
