/**
 * The Ranks section of a tribe group's Chiefs tab (#3001), rendered by
 * `tribe_group_settings_component?section=ranks`:
 *   GET                              the list
 *   POST ?op=add                     add one (name, code, discord_role)
 *   POST ?op=save&rank=<id>          rename / reorder (and give a Discord role, People Team)
 *   POST ?op=unlink&rank=<id>        take its Discord role off (People Team)
 *   POST ?op=delete&rank=<id>        remove one
 * A form carries role_field only when the viewer may change Discord roles,
 * so an unticked box means "no role" only for them.
 */
import { get_group_ranks, save_group_rank } from '@helpers/api.minmatar.org/tribes'
import type { TribeGroupRanks } from '@dtypes/api.minmatar.org'

export interface RanksSection {
    data:        TribeGroupRanks | null
    status:      { kind: 'success' | 'error', message: string } | null
    error:       any
    /** An unknown op, or save/delete without a valid rank: the partial returns 400. */
    bad_request: boolean
}

const BAD: RanksSection = { data: null, status: null, error: null, bad_request: true }

export async function ranks_section(
    auth_token: string,
    group_id: number,
    request: Request,
    params: URLSearchParams,
    t: (key: any) => string,
): Promise<RanksSection> {
    let data: TribeGroupRanks | null = null
    let status: RanksSection['status'] = null
    try {
        if (request.method === 'POST') {
            const op = params.get('op')
            const rank_id = parseInt(params.get('rank') ?? '')
            if (op !== 'add' && op !== 'save' && op !== 'delete' && op !== 'unlink') return BAD
            if (op !== 'add' && !(Number.isFinite(rank_id) && rank_id > 0)) return BAD
            const form = op === 'delete' || op === 'unlink' ? null : await request.formData()
            // A save only ever gives a role: taking one off is its own, confirmed, op.
            const role = form?.has('role_field') ? form.get('discord_role') === '1' : undefined
            const role_name = String(form?.get('role_name') ?? '').trim()
            const order = form ? parseInt(String(form.get('sort_order') ?? '')) : NaN
            const result = op === 'add'
                ? await save_group_rank(auth_token, group_id, null, {
                    name: String(form?.get('name') ?? ''),
                    code: String(form?.get('code') ?? ''),
                    discord_role: role ?? false,
                    role_name,
                })
                : op === 'save'
                    ? await save_group_rank(auth_token, group_id, rank_id, {
                        name: String(form?.get('name') ?? ''),
                        ...(Number.isFinite(order) ? { sort_order: order } : {}),
                        ...(role ? { discord_role: true, ...(role_name ? { role_name } : {}) } : {}),
                    })
                    : op === 'unlink'
                        ? await save_group_rank(auth_token, group_id, rank_id, { discord_role: false })
                        : await save_group_rank(auth_token, group_id, rank_id, null)
            data = result.data
            status = result.error
                ? { kind: 'error', message: result.error }
                : { kind: 'success', message: t(op === 'delete' ? 'tribes.ranks_edit.removed' : 'tribes.ranks_edit.saved') }
        }
        data ??= await get_group_ranks(auth_token, group_id)
    } catch (error) {
        return { data: null, status, error, bad_request: false }
    }
    return { data, status, error: null, bad_request: false }
}
