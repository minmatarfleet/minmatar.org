import { expect, within } from 'storybook/test'
import JumpCynoPilots from '@components/blocks/jump_planner/JumpCynoPilots.astro'
import { cyno_pilots } from '../../../fixtures/features/jump_planner'

export default {
    title: 'Features/Universe/JumpCynoPilots',
    component: JumpCynoPilots,
    parameters: {
        docs: {
            description: {
                component: 'The jump planner\'s "Light cynos for others" dialog: the pilot\'s characters with Cynosural Field Theory, where they have a cyno ship, and a switch for whether capital pilots may ask them. A switch saves by itself.',
            },
        },
    },
    argTypes: {
        pilots: { control: 'object', description: 'The characters that can light one (JumpCynoPilot[]).' },
        failed: { control: 'text', description: 'Why a switch was not saved.' },
    },
    args: { pilots: cyno_pilots },
}

type Play = { canvasElement: HTMLElement }

export const Pilots = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('checkbox', { name: 'Mara Kesh' })).toBeChecked()
        await expect(canvas.getByRole('checkbox', { name: /Tivra Nohl/ })).not.toBeChecked()
        await expect(canvas.getByText('Arazu in Tovrin, and 1 more')).toBeVisible()
        await expect(canvas.getByText('No cyno ship seen')).toBeVisible()
    },
}

export const Nobody = {
    args: { pilots: [] },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('None of your pilots has Cynosural Field Theory.')).toBeVisible()
    },
}

export const NotSaved = {
    args: { failed: "That didn't work. Try again." },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('alert')).toBeVisible()
    },
}
