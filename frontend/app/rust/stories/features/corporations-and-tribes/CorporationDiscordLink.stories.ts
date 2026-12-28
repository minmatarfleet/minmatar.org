import { expect, within } from 'storybook/test'
import CorporationDiscordLink from '@components/blocks/CorporationDiscordLink.astro'

export default {
    title: 'Features/Corporations and tribes/CorporationDiscordLink',
    component: CorporationDiscordLink,
    parameters: {
        docs: {
            description: {
                component: "The Discord logo after share on a corporation's title, linking to its invite. A corporation without a Discord has none.",
            },
        },
    },
    argTypes: {
        invite_url: { control: 'text', description: "The corporation's `discord_invite_url`." },
    },
    args: { invite_url: 'https://discord.gg/rattini' },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Discord' })).toHaveAttribute('href', 'https://discord.gg/rattini')
    },
}

export const NoDiscord = {
    args: { invite_url: null },
    parameters: { rust: { allow_empty: true } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByRole('link')).toBeNull()
    },
}
