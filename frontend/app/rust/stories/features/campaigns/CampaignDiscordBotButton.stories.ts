import { expect, screen, userEvent, waitFor, within } from 'storybook/test'
import CampaignDiscordBotButton from '@components/blocks/CampaignDiscordBotButton.astro'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignDiscordBotButton',
    component: CampaignDiscordBotButton,
    parameters: {
        docs: {
            description: {
                component: 'Opens what our bot may do on one of a campaign\'s Discord servers (`DiscordBotAbilities`, loaded when it opens). Without `server` it adds the bot to one.',
            },
        },
    },
    argTypes: {
        slug: { control: 'text' },
        purpose: { control: 'inline-radio', options: ['link', 'ours'] },
        server: { control: 'object' },
        label: { control: 'text' },
    },
    args: { slug: 'northern-push', purpose: 'link' },
}

export const LinkAServer = {
    play: async ({ canvasElement }: PlayArgs) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Link a Discord server' }))
        await waitFor(() => expect(screen.getByRole('heading', { name: 'Link your Discord server' })).toBeVisible())
    },
}

export const Administrator = {
    name: 'Still an administrator',
    args: { server: { id: '4242', name: 'Amber Guard', is_administrator: true } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Reduce permissions' })).toBeVisible()
    },
}

export const Linked = {
    args: { server: { id: '4242', name: 'Amber Guard' } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('button', { name: 'What the bot can do' })).toBeVisible()
    },
}
