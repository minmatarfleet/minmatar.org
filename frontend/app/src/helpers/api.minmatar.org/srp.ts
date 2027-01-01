import { query_string } from '@helpers/string'
import { api_request, api_status_is } from '@helpers/api.minmatar.org/client'
import type {
    SRP,
    SRPStatus,
    SRPFilter,
    SRPRequest,
    KillmailResolve,
    SRPProgram,
    SRPStatsOverview,
    SRPProgramAmount,
    SRPRecalculationPreview,
    SRPRecalculationResult,
    SRPPatchResult,
    SRPPaidRequest,
    SRPList,
    SrpClaimableLoss,
    SrpFleetRole,
    SrpMyTotals,
    SrpRole,
} from '@dtypes/api.minmatar.org'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/srp`

export async function get_fleet_srp(access_token:string, srp_filter:SRPFilter) {
    const { fleet_id, status, user_id } = srp_filter

    const query_params = {
        ...(fleet_id && { fleet_id }),
        ...(status && { status }),
        ...(user_id && { user_id }),
    };

    const query = query_string(query_params)

    const ENDPOINT = `${API_ENDPOINT}${query ? `?${query}` : ''}`

    return await api_request<SRP[]>(ENDPOINT, {
        token: access_token,
        error: 'Error fetching fleet SRPs',
    })
}

/**
 * Every SRP request on one fleet, for its FC (who created it) or an SRP
 * processor. `can_review_fleet` is false for anyone else, who gets only their own.
 */
export async function get_fleet_srp_review(access_token:string, fleet_id:number) {
    return await api_request<SRPList>(`${API_ENDPOINT}/v2/requests?fleet_id=${fleet_id}&limit=100`, {
        token: access_token,
        error: 'Error fetching the fleet SRP requests',
    })
}

/** The caller's fleet losses SRP still pays for, first to expire first. */
export async function get_srp_losses(access_token:string) {
    return await api_request<SrpClaimableLoss[]>(`${API_ENDPOINT}/losses`, {
        token: access_token,
        error: 'Error reading your losses',
    })
}

export async function create_fleet_srp(access_token:string, srp_request:SRPRequest) {
    return await api_status_is(API_ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: srp_request,
        error: 'Error creating fleet SRP',
    })
}

/** Why the pilot's decision mail won't arrive, or null when it was sent, is queued to go out later, or isn't needed. */
export function decision_mail_error(result:SRPPatchResult | null | undefined): string | null {
    const status = result?.evemail_status
    return status && !['Success', 'Queued', 'N/A'].includes(status) ? status : null
}

/**
 * Saves the decision; `evemail_status` says whether the pilot's EVE mail went out (`decision_mail_error`).
 * A rejection needs `reason` (the API answers 400 without one); it goes in the pilot's mail.
 */
export async function update_fleet_srp(access_token:string, status:SRPStatus, reimbursement_id:number, reason?:string) {
    return await api_request<SRPPatchResult>(`${API_ENDPOINT}/${reimbursement_id}`, {
        method: 'PATCH',
        token: access_token,
        body: {
            status: status,
            ...(reason && { reason }),
        },
        error: 'Error updating fleet SRP',
    })
}

/** Records that a claim was paid in game, or takes that back. Fails with who paid it when someone already did. */
export async function set_srp_paid(access_token:string, reimbursement_id:number, paid:boolean) {
    return await api_request<SRP>(`${API_ENDPOINT}/v2/requests/${reimbursement_id}/paid`, {
        method: 'PATCH',
        token: access_token,
        body: { paid } satisfies SRPPaidRequest,
        error: 'Error saving the SRP payment',
    })
}

/** Reads a zKillboard or EVE link; with a fleet it also checks the loss against that fleet (`fleet_check`). */
export async function resolve_killmail(access_token:string, external_killmail_link:string, fleet_id?:number) {
    return await api_request<KillmailResolve>(`${API_ENDPOINT}/resolve-killmail`, {
        method: 'POST',
        token: access_token,
        body: {
            external_killmail_link: external_killmail_link,
            ...(fleet_id && { fleet_id }),
        },
        error: 'Error resolving killmail',
    })
}

export async function get_srp_programs(access_token:string) {
    return await api_request<SRPProgram[]>(`${API_ENDPOINT}/programs`, {
        token: access_token,
        error: 'Error reading SRP programs',
    })
}

export async function get_srp_stats(access_token:string) {
    return await api_request<SRPStatsOverview>(`${API_ENDPOINT}/stats/overview`, {
        token: access_token,
        error: 'Error reading SRP stats overview',
    })
}

export async function set_srp_program_amount(access_token:string, program_id:number, srp_value:number) {
    return await api_request<SRPProgramAmount>(`${API_ENDPOINT}/programs/${program_id}/amount`, {
        method: 'POST',
        token: access_token,
        body: { srp_value },
        error: 'Error saving SRP amount',
    })
}

export async function get_srp_recalculation_preview(access_token:string) {
    return await api_request<SRPRecalculationPreview>(`${API_ENDPOINT}/programs/recalculate`, {
        token: access_token,
        error: 'Error previewing SRP recalculation',
    })
}

export async function recalculate_outstanding_srp(access_token:string) {
    return await api_request<SRPRecalculationResult>(`${API_ENDPOINT}/programs/recalculate`, {
        method: 'POST',
        token: access_token,
        error: 'Error recalculating SRP',
    })
}

/** One hull's outstanding requests filed at an amount it no longer pays. */
export async function get_srp_hull_recalculation_preview(access_token:string, ship_type_id:number) {
    return await api_request<SRPRecalculationPreview>(`${API_ENDPOINT}/programs/recalculate?${query_string({ ship_type_id: String(ship_type_id) })}`, {
        token: access_token,
        error: 'Error previewing SRP recalculation',
    })
}

/** Pay one hull's requests filed at an old amount at the current amount. */
export async function recalculate_srp_hull(access_token:string, ship_type_id:number) {
    return await api_request<SRPRecalculationResult>(`${API_ENDPOINT}/programs/recalculate?${query_string({ ship_type_id: String(ship_type_id) })}`, {
        method: 'POST',
        token: access_token,
        error: 'Error recalculating SRP',
    })
}

/** Keep one hull's requests at the amounts they were filed at. */
export async function keep_srp_filed_amounts(access_token:string, ship_type_id:number) {
    return await api_request<SRPRecalculationResult>(`${API_ENDPOINT}/programs/recalculate/keep?${query_string({ ship_type_id: String(ship_type_id) })}`, {
        method: 'POST',
        token: access_token,
        error: 'Error keeping SRP amounts',
    })
}

/** Put a hull on another fleet role's card. */
export async function set_srp_program_role(access_token:string, program_id:number, fleet_role:SrpFleetRole) {
    return await api_request<{ program_id:number, fleet_role:SrpFleetRole }>(`${API_ENDPOINT}/programs/${program_id}`, {
        method: 'PATCH',
        token: access_token,
        body: { fleet_role },
        error: 'Error saving the fleet role',
    })
}

export async function get_srp_roles(access_token:string) {
    return await api_request<SrpRole[]>(`${API_ENDPOINT}/stats/roles`, {
        token: access_token,
        error: 'Error reading what SRP pays',
    })
}

export async function get_my_srp_totals(access_token:string) {
    return await api_request<SrpMyTotals>(`${API_ENDPOINT}/stats/mine`, {
        token: access_token,
        error: 'Error reading what SRP paid you',
    })
}

/** Add a hull to SRP with its first amount. */
export async function add_srp_program(access_token:string, eve_type_id:number, srp_value:number, fleet_role?:SrpFleetRole) {
    return await api_request<SRPProgramAmount>(`${API_ENDPOINT}/programs`, {
        method: 'POST',
        token: access_token,
        body: { eve_type_id, srp_value, fleet_role },
        error: 'Error adding the hull',
    })
}
