/**
 * What our bot may do on a Discord server (DiscordBotAbilities): the words for
 * each ability, and the picks a connect link carries to the API.
 */
import type { DiscordBotAccess } from '@dtypes/api.minmatar.org'
import type { ui } from '@i18n/ui'

type UiKey = keyof typeof ui['en']

/** What someone picked before Discord's page opens. */
export interface DiscordBotPick {
    /** Ability keys, comma separated; `''` for only what is always on. Left out, the API decides. */
    allow?:     string;
    /** The server a change is for (campaigns, which can have several). */
    server?:    string;
}

/** The picks a `DiscordBotAbilities` form sent to a connect page. A link without `picked` sent none. */
export function discord_bot_pick(params: URLSearchParams): DiscordBotPick {
    const server = params.get('server') ?? ''
    return {
        ...(params.has('picked') ? { allow: params.getAll('allow').filter((key) => /^[a-z]+$/.test(key)).join(',') } : {}),
        ...(/^\d+$/.test(server) ? { server } : {}),
    }
}

/** The picks as the end of the API's connect URL. */
export function discord_bot_pick_query(pick: DiscordBotPick): string {
    return (pick.allow === undefined ? '' : `&allow=${encodeURIComponent(pick.allow)}`) +
        (pick.server ? `&server=${pick.server}` : '')
}

/** A connect link that keeps what is on and adds one ability ("Allow in Discord"). */
export function discord_bot_allow_query(access: DiscordBotAccess, ability: string): string {
    const params = new URLSearchParams({ picked: '1' })
    for (const row of access.abilities)
        if (!row.always && (row.on || row.key === ability)) params.append('allow', row.key)
    return params.toString()
}

/** Whether the bot's role is known not to allow this. */
export function discord_bot_missing(access: DiscordBotAccess, ability: string): boolean {
    return access.known && !access.administrator && access.abilities.some((row) => row.key === ability && !row.on)
}

/** What the bot does, in the words of the page it is on. */
export function discord_bot_ability_key(use: string, ability: string): UiKey {
    return `discord_bot.${use}.${ability}` as UiKey
}

/** Discord's own name for the permission, so our list and Discord's page match. */
export function discord_bot_permission_key(ability: string): UiKey {
    return `discord_bot.permission.${ability}` as UiKey
}

/** Adds what Discord sent someone back with to the partial that reports it. */
export function with_discord_bot_return(url: string, params: URLSearchParams): string {
    const back = new URLSearchParams()
    for (const key of ['discord_bot', 'discord_bot_error']) {
        const value = params.get(key)
        if (value) back.set(key, value)
    }
    return back.size ? `${url}${url.includes('?') ? '&' : '?'}${back}` : url
}

const CONNECT_ERRORS: Record<string, UiKey> = {
    denied: 'discord_bot.cancelled',
    alliance_server: 'discord_bot.error_main_server',
    guild_taken: 'discord_bot.error_taken',
    missing_guild: 'discord_bot.error_missing_guild',
    not_allowed: 'discord_bot.error_not_allowed',
    session_expired: 'discord_bot.error_session_expired',
}

/**
 * Alpine scope for a page with two `DiscordSectionPart` forms: `editing` is the part
 * with unsaved changes, `''` for none.
 */
export const DISCORD_SECTION_SCOPE = {
    'x-data': "{ editing: '' }",
    'x-on:change': `
        const part = $event.target.closest('[data-discord-part]')
        if (part && !$event.target.closest('[data-save-bar-ignore]')) editing = part.dataset.discordPart`,
    'x-on:reset': "editing = ''",
}

/**
 * What to say when Discord sends someone back, from `discord_bot` and `discord_bot_error`.
 * `list_shown`: the list is on the page, so the message can point at it.
 */
export function discord_bot_flash(params: URLSearchParams, list_shown = true): { kind: 'success' | 'error', key: UiKey } | null {
    if (params.get('discord_bot') === 'connected')
        return { kind: 'success', key: list_shown ? 'discord_bot.done' : 'discord_bot.updated' }
    const error = params.get('discord_bot_error')
    return error ? { kind: 'error', key: CONNECT_ERRORS[error] ?? 'discord_bot.error' } : null
}
