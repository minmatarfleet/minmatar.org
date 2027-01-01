// Fixtures for Admin › Discord servers (#4210). Every name is invented.
import type { ManageDiscordServer } from '@dtypes/api.minmatar.org'

const POST = ['View Channels', 'Send Messages', 'Send Messages in Threads', 'Embed Links', 'Attach Files', 'Add Reactions', 'Read Message History', 'Mention @everyone, @here and All Roles']

export const discord_main_server: ManageDiscordServer = {
    id: '100',
    name: 'Our main server',
    reason: 'administrator',
    is_main: true,
    used_by: [],
    answered: true,
    lost_channels: [
        { id: '11', name: 'private-one' },
        { id: '12', name: 'private-two' },
    ],
    groups: [
        { key: 'main_post', permissions: POST, off: [] },
        { key: 'main_threads', permissions: ['Create Public Threads', 'Create Private Threads', 'Manage Threads', 'Pin Messages'], off: [] },
        { key: 'main_roles', permissions: ['Manage Roles', 'Manage Nicknames'], off: [] },
        { key: 'main_invite', permissions: ['Create Invite'], off: [] },
        { key: 'main_events', permissions: ['Create Events'], off: [] },
        { key: 'main_channels', permissions: ['Manage Channels'], off: [] },
    ],
    extra: [],
}

export const discord_corporation_server: ManageDiscordServer = {
    id: '200',
    name: 'Cinder Public',
    reason: 'kicks',
    is_main: false,
    used_by: ['Cinder Works'],
    answered: true,
    lost_channels: [],
    groups: [
        { key: 'view', permissions: ['View Channels'], off: [] },
        { key: 'invite', permissions: ['Create Invite'], off: [] },
        { key: 'kick', permissions: ['Kick Members'], off: [] },
    ],
    extra: [],
}
