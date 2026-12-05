/**
 * The Requirements section of a tribe group's Chiefs tab (#3001), rendered
 * by `tribe_group_settings_component?section=requirements`:
 *   GET                      the list
 *   GET ?edit=new|<id>       the editor for a new or existing requirement
 *   POST ?edit=…  op=add_skill|add_ship|remove_skill:<i>|remove_ship:<i>
 *                            the editor again with the row added or removed
 *   POST ?edit=…  op=save    save it, then the list (or the editor with the reason)
 *   POST ?op=delete&requirement=<id>   remove one, then the list
 */
import { get_group_requirements, save_group_requirement } from '@helpers/api.minmatar.org/tribes'
import { get_type_names } from '@helpers/sde/items'
import type { TribeGroupRequirements } from '@dtypes/api.minmatar.org'
import {
    apply_op,
    draft_from_form,
    draft_from_requirement,
    draft_to_body,
    draft_type_ids,
    is_draft_op,
    type RequirementDraft,
} from '@helpers/tribe_group_requirements'

export interface RequirementsSection {
    data:       TribeGroupRequirements | null
    editing:    { id: number | null, draft: RequirementDraft, names: Record<number, string> } | null
    status:     { kind: 'success' | 'error', message: string } | null
    error:      any
    /** The request can't be answered (a bad id): the partial returns 400. */
    bad_request: boolean
}

export async function requirements_section(
    auth_token: string,
    group_id: number,
    request: Request,
    params: URLSearchParams,
    t: (key: any) => string,
): Promise<RequirementsSection> {
    const edit = params.get('edit')
    const editing_id = edit && edit !== 'new' ? parseInt(edit) : null
    if (editing_id !== null && !Number.isFinite(editing_id))
        return { data: null, editing: null, status: null, error: null, bad_request: true }

    let data: TribeGroupRequirements | null = null
    let draft: RequirementDraft | null = null
    let status: RequirementsSection['status'] = null

    try {
        if (request.method === 'POST') {
            const op = params.get('op')
            if (op === 'delete') {
                const requirement_id = parseInt(params.get('requirement') ?? '')
                if (!Number.isFinite(requirement_id))
                    return { data: null, editing: null, status: null, error: null, bad_request: true }
                const result = await save_group_requirement(auth_token, group_id, requirement_id, null)
                data = result.data
                status = result.error
                    ? { kind: 'error', message: result.error }
                    : { kind: 'success', message: t('tribes.requirements_edit.removed') }
            } else if (edit) {
                const form = await request.formData()
                const [form_op, index] = String(form.get('op') ?? '').split(':')
                draft = draft_from_form(form)
                if (is_draft_op(form_op)) {
                    draft = apply_op(draft, form_op, parseInt(index ?? '-1'))
                } else if (form_op === 'save') {
                    const result = await save_group_requirement(auth_token, group_id, editing_id, draft_to_body(draft))
                    if (result.data) {
                        data = result.data
                        draft = null
                        status = { kind: 'success', message: t('tribes.requirements_edit.saved') }
                    } else {
                        status = { kind: 'error', message: result.error ?? t('tribes.requirements_edit.failed') }
                    }
                } else {
                    return { data: null, editing: null, status: null, error: null, bad_request: true }
                }
            } else {
                return { data: null, editing: null, status: null, error: null, bad_request: true }
            }
        }

        data ??= await get_group_requirements(auth_token, group_id)

        // Opening the editor: from the stored requirement, or one empty row.
        if (data && !draft && edit && request.method === 'GET')
            draft = draft_from_requirement(editing_id ? data.requirements.find((r) => r.id === editing_id) : null)
    } catch (error) {
        return { data: null, editing: null, status, error, bad_request: false }
    }

    if (!data || !draft)
        return { data, editing: null, status, error: null, bad_request: false }

    // Names for the editor's rows: the API's for stored types, the SDE's for new picks.
    const api_names: Record<number, string> = {}
    for (const requirement of data.requirements) {
        for (const skill of requirement.qualifying_skills) if (skill.skill_name) api_names[skill.skill_type_id] = skill.skill_name
        for (const ship of requirement.asset_types) if (ship.type_name) api_names[ship.type_id] = ship.type_name
    }
    const unnamed = draft_type_ids(draft).filter((id) => !api_names[id])
    const sde_names = unnamed.length ? Object.fromEntries(await get_type_names(unnamed).catch(() => new Map())) : {}
    return {
        data,
        editing: { id: editing_id, draft, names: { ...sde_names, ...api_names } },
        status,
        error: null,
        bad_request: false,
    }
}
