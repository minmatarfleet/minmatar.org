import { expect, userEvent, waitFor, within } from 'storybook/test'
import DiscordCorporationAdd from '@components/blocks/DiscordCorporationAdd.astro'
import { DISCORD_ROLES } from '../../../fixtures/features/corporation-discord'

type PlayArgs = { canvasElement: HTMLElement }

const corporations = [
    { corporation_id: 98000002, name: 'Cinder Foundry', ticker: 'FNDRY', leads: false },
    { corporation_id: 98000003, name: 'Cinder Haulage', ticker: 'HAUL', leads: false },
]

export default {
    title: 'Features/Corporations and tribes/DiscordCorporationAdd',
    component: DiscordCorporationAdd,
    parameters: {
        docs: { description: { component: 'The pop-up that adds another corporation to a corporation\'s Discord (#4236): which one, and the role its members get. Loaded into the site\'s modal.' } },
    },
    argTypes: {
        corporations: { control: 'object', description: 'The ones this person leads come first, and need no answer.' },
        roles: { control: 'object', description: 'The roles no row uses yet.' },
        post_url: { control: 'text' },
        target: { control: 'text', description: 'The section the answer replaces.' },
    },
    args: { corporations, roles: DISCORD_ROLES.slice(1), post_url: '/partials/corporation_discord_component/', target: '#corporation-discord' },
}

export const AskTheirCeo = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        const which = canvas.getByRole('combobox', { name: 'Corporation' })
        await expect(which).toHaveValue('')
        await userEvent.selectOptions(which, '98000002')
        await expect(canvas.getByText('Its CEO gets a Discord message to accept.')).toBeVisible()
        await waitFor(() => expect(canvasElement.querySelector('img')?.src).toContain('98000002'))
    },
}

export const YouLeadBoth = {
    args: { corporations: [{ ...corporations[1], leads: true }, corporations[0]] },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('combobox', { name: 'Corporation' })).toHaveValue('98000003')
        await waitFor(() => expect(canvas.getByText('Its CEO gets a Discord message to accept.')).not.toBeVisible())
    },
}

export const NobodyLeftToAdd = {
    args: { corporations: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText(/is already here/)).toBeVisible()
    },
}
