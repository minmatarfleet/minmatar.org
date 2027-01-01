import { expect, within } from 'storybook/test'
import DiscordServerOffer from '@components/blocks/DiscordServerOffer.astro'

type PlayArgs = { canvasElement: HTMLElement }

const offer = {
    id: 7,
    guild_name: 'Cinder Public',
    role_name: 'Foundry',
    from_corporation: { corporation_id: 98000001, name: 'Cinder Vanguard', ticker: 'CNDR' },
}

export default {
    title: 'Features/Corporations and tribes/DiscordServerOffer',
    component: DiscordServerOffer,
    parameters: {
        docs: { description: { component: 'Another corporation added this one to its Discord (#4236): what its pilots get there, and Accept or Decline. Put it in a form.' } },
    },
    argTypes: { offer: { control: 'object', description: 'The API\'s DiscordServerOffer.' } },
    args: { offer },
}

export const WithARole = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Cinder Vanguard added you to its Discord' })).toBeVisible()
        await expect(canvas.getByText(/Your pilots get the Foundry role there/)).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Accept' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Decline' })).toBeVisible()
    },
}

export const WithoutARole = {
    args: { offer: { ...offer, role_name: null } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText(/Your pilots count as members there/)).toBeVisible()
    },
}
