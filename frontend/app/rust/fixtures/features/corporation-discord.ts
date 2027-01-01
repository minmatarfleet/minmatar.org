// Fixtures for a corporation's Discord setup (#4210, #4236). Every corporation is invented.
import type { CorporationDiscordSettings, DiscordAddableCorporation, DiscordAddedCorporation, DiscordServerOffer } from '@dtypes/api.minmatar.org'
import { discord_bot_access } from './corporations-and-tribes'

export const DISCORD_ROLES = ['Vanguard', 'Foundry', 'Hauler', 'Command'].map((name, index) => ({ id: String(index + 1), name }))

export const ADDED_CORPORATIONS: DiscordAddedCorporation[] = [
    { corporation_id: 98000002, name: 'Cinder Foundry', ticker: 'FNDRY', role_id: '2', problem: null, accepted: true, counts: true },
    { corporation_id: 98000003, name: 'Cinder Haulage', ticker: 'HAUL', role_id: '3', problem: null, accepted: false, counts: false },
]

/** What the pop-up offers someone who leads none of them. */
export const ADDABLE_CORPORATIONS: DiscordAddableCorporation[] = [
    { corporation_id: 98000002, name: 'Cinder Foundry', ticker: 'FNDRY', leads: false },
    { corporation_id: 98000003, name: 'Cinder Haulage', ticker: 'HAUL', leads: false },
]

export const discord_server_offer: DiscordServerOffer = {
    id: 7,
    guild_name: 'Cinder Public',
    role_name: 'Foundry',
    from_corporation: { corporation_id: 98000001, name: 'Cinder Vanguard', ticker: 'CNDR' },
}

/** Its own server with the bot working, members and directors with a role. */
export const corporation_discord_settings = (extra: Partial<CorporationDiscordSettings> = {}): CorporationDiscordSettings => ({
    corporation_id: 98000001,
    name: 'Cinder Vanguard',
    ticker: 'CNDR',
    exists: false,
    invite_url: null,
    status: null,
    guild_name: null,
    icon_url: null,
    checked_at: null,
    bot: {
        available: true,
        connected: true,
        status: 'ok',
        guild_name: 'Cinder Public',
        icon_url: null,
        channel_name: null,
        invite_url: 'https://discord.gg/cinderpublic',
        invite_expires_at: null,
        checked_at: '2027-01-01T10:00:00Z',
    },
    bot_access: discord_bot_access('corporation', ['view', 'invite', 'roles']),
    page_source: 'bot',
    role_sync: {
        can_manage_roles: true,
        checked: true,
        checked_at: '2027-01-01T10:00:00Z',
        roles: DISCORD_ROLES,
        mappings: [
            { state: 'member', role_id: '1', problem: null },
            { state: 'director', role_id: '4', problem: null },
        ],
        strip_on_leave: false,
        strip_checked_at: null,
        strip_last_count: 0,
        strip_held: null,
        strip_pending: [],
        strip_pending_total: 0,
        strip_recent: [],
    },
    added_corporations: [],
    offers: [],
    member_access: {
        policy: 'corporation',
        action: 'notify',
        grace_hours: 24,
        grace_choices: [24, 48, 168],
        can_kick_members: false,
        exemptions: [],
        pending: [],
        pending_total: 0,
        held: null,
        checked_at: null,
        last_removed_count: 0,
    },
    ...extra,
} as CorporationDiscordSettings)
