/** Admin › Discord servers: what the bot can do beyond what it needs, in words. */
import type { ManageDiscordServer, ManageDiscordServerRow } from '@dtypes/api.minmatar.org'
import type { ui } from '@i18n/ui'

type UiKey = keyof typeof ui['en']

const REASONS: Record<string, UiKey> = {
    administrator: 'admin.discord_administrator',
    unused: 'admin.discord_unused',
    kicks: 'admin.discord_kicks',
    gives_roles: 'admin.discord_gives_roles',
    other: 'admin.discord_other',
    unknown: 'admin.discord_unknown',
}

export interface DiscordServerGroup {
    title:      UiKey;
    servers:    { id: string, name: string, detail?: UiKey }[];
}

/** The servers to act on first, then the ones that are fine. */
export function discord_server_groups(servers: ManageDiscordServerRow[]): DiscordServerGroup[] {
    const row = ({ id, name, reason }: ManageDiscordServerRow) => ({ id, name, detail: reason ? REASONS[reason] ?? REASONS.other : undefined })
    const more = servers.filter(({ reason }) => reason && reason !== 'unknown')
    const fine = servers.filter(({ reason }) => !reason)
    const unknown = servers.filter(({ reason }) => reason === 'unknown')
    return [
        { title: 'admin.discord_more' as UiKey, servers: more.map(row) },
        { title: 'admin.discord_fine' as UiKey, servers: fine.map(row) },
        { title: 'admin.discord_not_read' as UiKey, servers: unknown.map(({ id, name }) => ({ id, name })) },
    ].filter((group) => group.servers.length > 0)
}

/** What the top of a server's page says. */
export function discord_server_lead(server: ManageDiscordServer): UiKey {
    if (!server.answered && server.reason === 'unknown') return 'discord_bot.unknown'
    if (server.reason === 'administrator') return 'admin.discord_lead_administrator'
    if (server.reason === 'unused') return 'admin.discord_lead_unused'
    if (server.extra.length > 0 || server.reason) return 'admin.discord_lead_more'
    return 'admin.discord_lead_fine'
}

/** What "Check now" found. */
export function discord_server_works(server: ManageDiscordServer): boolean {
    return server.answered && !server.reason && server.lost_channels.length === 0 &&
        server.groups.every((group) => group.off.length === 0)
}
