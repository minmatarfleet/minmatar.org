import { expect, within } from 'storybook/test'
import TribeGroupExternalGuildSettings from '@components/blocks/TribeGroupExternalGuildSettings.astro'
import {
    discord_bot_access,
    tribe_group_external_guild,
    tribe_group_external_guild_options,
} from '../../../fixtures/features/corporations-and-tribes'

const START = discord_bot_access('tribe_group', ['view', 'roles', 'invite'])

const PARTIAL = '/partials/tribe_group_settings_component/?section=external_guild&tribe_id=3&group_id=7'

export default {
    title: 'Features/Corporations and tribes/TribeGroupExternalGuildSettings',
    component: TribeGroupExternalGuildSettings,
    parameters: {
        docs: {
            description: {
                component: 'A tribe group\'s second Discord server on its Chiefs tab (#3001): members can join it and get its member role; leaving the group takes it away, and kicks only people the site added. Off pauses. Chiefs see the binding; the People Team (`can_edit`) binds the group or changes it. Picking a server reloads its role and channel pickers (`TribeGroupExternalGuildPickers`) through the partial\'s `view=options`.',
            },
        },
    },
    argTypes: {
        data: { control: 'object', description: 'GET /api/tribes/groups/{id}/external-guild.' },
        options: { control: 'object', description: 'The bound server\'s roles and channels (People Team).' },
        partial_url: { control: 'text' },
        group_id: { control: 'number' },
        status: { control: 'object' },
    },
    args: { data: tribe_group_external_guild, group_id: 7, partial_url: PARTIAL },
}

export const Chief = {
    name: 'A chief (read-only)',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Fishermen')).toBeVisible()
        await expect(canvas.getByText('#info-fl33t')).toBeVisible()
        await expect(canvas.getByText('Fisherman')).toBeVisible()
        await expect(canvas.getByText("On · 12 seats · 1 the bot couldn't remove (in the chiefs' tasks)")).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Save' })).toBeNull()
    },
}

export const NotBound = {
    args: { data: { binding: null, guilds: [], bot_access: START, bot_available: true, can_edit: false } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No second Discord server')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Add to Discord' })).toBeNull()
    },
}

export const PeopleTeam = {
    name: 'The People Team',
    args: {
        data: { ...tribe_group_external_guild, guilds: [{ id: '900', name: 'Another server' }], can_edit: true },
        options: tribe_group_external_guild_options,
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const server = canvas.getByRole('combobox', { name: /^Server/ })
        await expect(server).toHaveAttribute('hx-get', expect.stringContaining('view=options'))
        await expect(canvasElement.querySelector('select[name="guild_id"] option[selected]')).toHaveTextContent('Fishermen')
        await expect(canvasElement.querySelector('select[name="member_role_id"] option[selected]')).toHaveTextContent('Minmatar Fleet Alliance')
        await expect(canvasElement.querySelector('select[name="alert_channel_id"] option[selected]')).toHaveTextContent('#info-fl33t')
        await expect(canvas.getByRole('checkbox', { name: 'On' })).toBeChecked()
        await expect(canvas.getByRole('button', { name: 'Save' })).toBeVisible()
        await expect(canvas.getByText(/Off pauses; nobody is removed\./)).toBeVisible()
        await expect(canvas.getByText('Changing server or role leaves what people already have.')).toBeVisible()
    },
}

export const BotLeftTheServer = {
    name: 'The bot has left the bound server',
    args: { data: { ...tribe_group_external_guild, can_edit: true }, options: null },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent("Couldn't read this server's roles.")
        // The bound role and channel are still sent, so Off can be saved.
        await expect(canvasElement.querySelector('input[type="hidden"][name="member_role_id"]')).not.toBeNull()
        await expect(canvas.getByRole('button', { name: 'Save' })).toBeVisible()
    },
}

export const NoServers = {
    name: 'The People Team, no server yet',
    args: { data: { binding: null, guilds: [], bot_access: START, bot_available: true, can_edit: true } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Add to Discord' })).toBeVisible()
        await expect(canvas.getByRole('checkbox', { name: /Add members to the server/ })).toBeChecked()
        await expect(canvas.getByRole('checkbox', { name: /Remove people who leave the group/ })).not.toBeChecked()
        await expect(canvasElement.querySelector('input[name="group_id"]')).toHaveValue('7')
    },
}

export const BotNotSetUp = {
    name: 'The site can\'t add the bot',
    args: { data: { binding: null, guilds: [], bot_access: START, bot_available: false, can_edit: true } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/Add the bot to the server first/)).toBeVisible()
    },
}
