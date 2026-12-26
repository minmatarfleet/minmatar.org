/**
 * The About, Rules, Grants, Locks and Log sections of a tribe group's
 * Settings tab, rendered by `tribe_group_settings_component?section=...`:
 *   about   (chiefs)      GET the group's description and About text; POST saves them
 *   rules   (superusers)  GET join rules and switches; POST saves them
 *   grants  (superusers)  GET the pilot features the members hold; POST saves the ticked set
 *   locks   (superusers)  GET requirements and ranks; POST saves which are locked
 *   log     (superusers)  GET the group's configuration log
 * The API refuses what the viewer may not do; the sections only route forms.
 */
import {
    TribeStructureError,
    get_config_log,
    get_group_config,
    get_group_ranks,
    get_group_requirements,
    get_tribe_group,
    set_group_grant,
    set_group_lock,
    update_group_about,
    update_group_rules,
} from '@helpers/api.minmatar.org/tribes'
import type {
    TribeConfigLog,
    TribeGroup,
    TribeGroupConfig,
    TribeGroupRanks,
    TribeGroupRequirements,
    TribeGroupRulesPatch,
} from '@dtypes/api.minmatar.org'

export type ConfigSectionName = 'about' | 'rules' | 'grants' | 'locks' | 'log'

export const CONFIG_SECTIONS: ConfigSectionName[] = ['about', 'rules', 'grants', 'locks', 'log']

export interface ConfigSection {
    name:         ConfigSectionName
    group:        TribeGroup | null
    config:       TribeGroupConfig | null
    requirements: TribeGroupRequirements | null
    ranks:        TribeGroupRanks | null
    log:          TribeConfigLog | null
    status:       { kind: 'success' | 'error', message: string } | null
    error:        any
    /** The viewer may not see this section: the partial answers 403. */
    forbidden:    boolean
}

interface FormValues {
    get(name: string): FormDataEntryValue | null;
    getAll(name: string): FormDataEntryValue[];
}

const ids = (values: FormDataEntryValue[]): number[] => [
    ...new Set(values.map((value) => parseInt(String(value))).filter((id) => Number.isFinite(id) && id > 0)),
]

/** The rules form: every switch is always on the form, so unticked means off. */
export function rules_patch(form: FormValues): TribeGroupRulesPatch {
    return {
        required_token_type: String(form.get('required_token_type') ?? '').trim(),
        require_off_trial: form.get('require_off_trial') === 'on',
        allowed_affiliation_ids: ids(form.getAll('allowed_affiliation_ids')),
        invite_only: form.get('invite_only') === 'on',
        posts_enabled: form.get('posts_enabled') === 'on',
        fleets_enabled: form.get('fleets_enabled') === 'on',
        events_enabled: form.get('events_enabled') === 'on',
        allow_open_fleets: form.get('allow_open_fleets') === 'on',
        allow_alliance_posts: form.get('allow_alliance_posts') === 'on',
        roster_hidden: form.get('roster_hidden') === 'on',
    }
}

/** What changes between the ticked ids and the ones locked now. */
export function lock_changes(current: { id: number, locked: boolean }[], ticked: number[]) {
    const wanted = new Set(ticked)
    return current
        .filter((item) => item.locked !== wanted.has(item.id))
        .map((item) => ({ id: item.id, locked: wanted.has(item.id) }))
}

/** The grants that differ from the ticked codes (only features that exist). */
export function grant_changes(current: { code: string, granted: boolean, available?: boolean }[], ticked: string[]) {
    const wanted = new Set(ticked)
    return current
        .filter((grant) => grant.available !== false && grant.granted !== wanted.has(grant.code))
        .map((grant) => ({ code: grant.code, granted: wanted.has(grant.code) }))
}

export async function config_section(
    auth_token: string,
    name: ConfigSectionName,
    tribe_id: number,
    group_id: number,
    request: Request,
    can_configure: boolean,
    t: (key: any) => string,
): Promise<ConfigSection> {
    const result: ConfigSection = {
        name, group: null, config: null, requirements: null, ranks: null, log: null,
        status: null, error: null, forbidden: false,
    }
    // The About text is the chiefs'; the rest is for tribes.configure holders.
    if (name !== 'about' && !can_configure) return { ...result, forbidden: true }
    try {
        const group = await get_tribe_group(tribe_id, group_id, auth_token)
        if (!group.can_manage) return { ...result, forbidden: true }
        result.group = group
        if (request.method === 'POST') {
            const form = await request.formData()
            try {
                if (name === 'about') {
                    await update_group_about(auth_token, group_id, {
                        description: String(form.get('description') ?? ''),
                        content: String(form.get('content') ?? ''),
                    })
                    result.group = await get_tribe_group(tribe_id, group_id, auth_token)
                } else if (name === 'rules') {
                    await update_group_rules(auth_token, group_id, rules_patch(form))
                } else if (name === 'grants') {
                    const current = (await get_group_config(auth_token, group_id))?.grants ?? []
                    for (const change of grant_changes(current, form.getAll('grant').map(String)))
                        await set_group_grant(auth_token, group_id, change.code, change.granted)
                } else if (name === 'locks') {
                    const [requirements, ranks] = await Promise.all([
                        get_group_requirements(auth_token, group_id),
                        get_group_ranks(auth_token, group_id),
                    ])
                    for (const change of lock_changes(requirements?.requirements ?? [], ids(form.getAll('lock_requirements'))))
                        await set_group_lock(auth_token, group_id, 'requirements', change.id, change.locked)
                    for (const change of lock_changes(ranks?.ranks ?? [], ids(form.getAll('lock_ranks'))))
                        await set_group_lock(auth_token, group_id, 'ranks', change.id, change.locked)
                }
                result.status = { kind: 'success', message: t('tribes.settings.saved') }
            } catch (failure) {
                const message = failure instanceof TribeStructureError ? failure.message : String((failure as Error).message)
                result.status = { kind: 'error', message: t('tribes.settings.error').replace('{error}', message) }
            }
        }
        if (name === 'rules' || name === 'grants')
            result.config = await get_group_config(auth_token, group_id)
        else if (name === 'locks')
            [result.requirements, result.ranks] = await Promise.all([
                get_group_requirements(auth_token, group_id),
                get_group_ranks(auth_token, group_id),
            ])
        else if (name === 'log')
            result.log = await get_config_log(auth_token, { group_id, limit: 25 })
    } catch (error) {
        result.error = error
    }
    return result
}
