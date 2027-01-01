import { expect, within } from 'storybook/test'
import AdminDiscordServer from '@components/blocks/admin/AdminDiscordServer.astro'
import { discord_corporation_server, discord_main_server } from '../../../fixtures/features/discord-servers'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Admin/AdminDiscordServer',
    component: AdminDiscordServer,
    parameters: {
        docs: {
            description: {
                component: 'One Discord server our bot is in: the steps, done by hand in Discord, that leave it with only what it needs. "Check now" reads Discord again.',
            },
        },
    },
    argTypes: {
        server: { control: false, description: 'GET /api/manage/discord-servers/{id}.' },
        checked: { control: 'boolean', description: 'Rendered by "Check now": say what it found.' },
    },
    args: { server: discord_main_server },
}

export const Administrator = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '1. Add the bot to these private channels' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Open #private-one in Discord' })).toHaveAttribute('href', 'https://discord.com/channels/100/11')
        await expect(canvas.getByRole('heading', { name: '2. Turn these on for its role' })).toBeVisible()
        await expect(canvas.getByRole('heading', { name: '3. Turn Administrator off' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Check now' })).toBeVisible()
    },
}

export const NotYet = {
    name: 'Checked, something is still off',
    args: {
        checked: true,
        server: {
            ...discord_main_server,
            reason: '',
            lost_channels: [],
            groups: discord_main_server.groups.map((group) => group.key === 'main_threads' ? { ...group, off: ['Pin Messages'] } : group),
        },
    },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Off: Pin Messages')).toBeVisible()
        await expect(canvas.getByRole('status')).toHaveTextContent('Not done yet')
    },
}

export const Works = {
    name: 'Checked, everything works',
    args: { checked: true, server: { ...discord_main_server, reason: '', lost_channels: [] } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('status')).toHaveTextContent('Everything works')
    },
}

export const MoreThanItNeeds = {
    name: 'A corporation\'s server',
    args: { server: discord_corporation_server },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('The bot can do more than it needs here. Change its role in Discord.')).toBeVisible()
        await expect(canvas.getByText('Used by Cinder Works')).toBeVisible()
    },
}

export const Unused = {
    name: 'Nothing uses it',
    args: { server: { ...discord_corporation_server, reason: 'unused', used_by: [], groups: [], extra: ['View Channels'] } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/Remove the bot from it in Discord/)).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Check now' })).toBeNull()
    },
}
