import { expect, within } from 'storybook/test'
import TribeGroupDiscordSettings from '@components/blocks/TribeGroupDiscordSettings.astro'
import { tribe_group_discord_channels, tribe_group_publishing } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/TribeGroupDiscordSettings',
    component: TribeGroupDiscordSettings,
    parameters: {
        docs: {
            description: {
                component: 'A tribe group\'s Discord settings: its channel, the role it mentions and the posts it gets. Only superusers choose the channel (`can_link_channel`), so chiefs can\'t look through channels that aren\'t theirs; a chief reads its name and saves the rest.',
            },
        },
    },
    argTypes: {
        settings: { control: 'object', description: 'GET /api/tribes/groups/{id}/publishing.' },
        channels: { control: 'object', description: 'The text channels, or null when they did not load or aren\'t theirs to pick from.' },
        status: { control: 'object' },
    },
    args: { settings: tribe_group_publishing, channels: null, tribe_id: 3, group_id: 7, tribe_name: 'Capitals', group_name: 'Dreads' },
}

export const Chief = {
    name: 'A chief (channel read-only)',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('#dreads')).toBeVisible()
        await expect(canvas.getByText('Only superusers can change it.')).toBeVisible()
        await expect(canvasElement.querySelector('[name="discord_channel_id"]')).toBeNull()
        await expect(canvasElement.querySelector('[name="roundup_enabled"]')).not.toBeNull()
        await expect(canvasElement.querySelector('button[type="submit"]')).not.toBeNull()
    },
}

export const Superuser = {
    args: { settings: { ...tribe_group_publishing, can_link_channel: true }, channels: tribe_group_discord_channels },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelector('[name="discord_channel_id"]')).not.toBeNull()
        await expect(canvas.queryByText('Only superusers can change it.')).toBeNull()
    },
}

export const ChannelsDidNotLoad = {
    args: { settings: { ...tribe_group_publishing, can_link_channel: true } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/^Channels didn't load/)).toBeVisible()
    },
}
