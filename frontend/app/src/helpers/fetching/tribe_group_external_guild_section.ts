/**
 * The external Discord server section of a tribe group's Chiefs tab (#3001),
 * rendered by `tribe_group_settings_component?section=external_guild`:
 *   GET                          the binding (chiefs read it; the People Team gets the form)
 *   GET ?view=options&guild_id=  the role and channel pickers for that server
 *   POST ?op=save                save the form, then render it again
 */
import {
    get_group_external_guild,
    get_group_external_guild_options,
    save_group_external_guild,
} from '@helpers/api.minmatar.org/tribes'
import { discord_bot_flash } from '@helpers/discord_bot'
import type { TribeGroupExternalGuild, TribeGroupExternalGuildOptions } from '@dtypes/api.minmatar.org'

export interface ExternalGuildSection {
    /** Only the role and channel pickers (?view=options). */
    pickers_only: boolean
    data:         TribeGroupExternalGuild | null
    options:      TribeGroupExternalGuildOptions | null
    status:       { kind: 'success' | 'error', message: string } | null
    error:        any
    bad_request:  boolean
}

export async function external_guild_section(
    auth_token: string,
    group_id: number,
    request: Request,
    params: URLSearchParams,
    t: (key: any) => string,
): Promise<ExternalGuildSection> {
    const empty = { data: null, options: null, status: null, error: null }
    if (params.get('view') === 'options') {
        const options = await get_group_external_guild_options(auth_token, group_id, params.get('guild_id') ?? '')
        return { ...empty, pickers_only: true, options, bad_request: false }
    }
    if (request.method === 'POST' && params.get('op') !== 'save')
        return { ...empty, pickers_only: false, bad_request: true }

    let data: TribeGroupExternalGuild | null = null
    let options: TribeGroupExternalGuildOptions | null = null
    // Set when Discord sends the People Team back from adding the bot.
    const flash = request.method === 'POST' ? null : discord_bot_flash(params, false)
    let status: ExternalGuildSection['status'] = flash && { kind: flash.kind, message: t(flash.key) }
    try {
        if (request.method === 'POST') {
            const form = await request.formData()
            const result = await save_group_external_guild(auth_token, group_id, {
                guild_id: String(form.get('guild_id') ?? ''),
                member_role_id: String(form.get('member_role_id') ?? ''),
                alert_channel_id: String(form.get('alert_channel_id') ?? '') || null,
                is_active: form.get('is_active') === '1',
            })
            data = result.data
            status = result.error
                ? { kind: 'error', message: result.error }
                : { kind: 'success', message: t('tribes.external_guild_edit.saved') }
        }
        data ??= await get_group_external_guild(auth_token, group_id)
        // The People Team's form opens on the bound server, or the first one offered.
        const server = data?.binding?.guild_id ?? data?.guilds[0]?.id
        if (data?.can_edit && server)
            options = await get_group_external_guild_options(auth_token, group_id, server)
    } catch (error) {
        return { ...empty, pickers_only: false, status, error, bad_request: false }
    }
    return { pickers_only: false, data, options, status, error: null, bad_request: false }
}
