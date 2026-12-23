import { expect, within } from 'storybook/test'
import CorporationPeople from '@components/blocks/CorporationPeople.astro'
import { LEADERSHIP } from '../../../fixtures/features/corporation_page'

export default {
    title: 'Features/Corporations and tribes/CorporationPeople',
    component: CorporationPeople,
    parameters: {
        docs: {
            description: {
                component: "The CEO, directors and recruiters of a corporation, on the About tab of its page. The People tab (`everyone`) adds the structure managers. A pilot with two roles shows once.",
            },
        },
    },
    argTypes: {
        leadership: { control: 'object' },
        everyone: { control: 'boolean', description: 'Also the structure managers.' },
    },
    args: { leadership: LEADERSHIP },
}

type Play = { canvasElement: HTMLElement }

export const About = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByText('Victor Savior')).toBeNull()
    },
}

export const Everyone = {
    args: { everyone: true },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Victor Savior')).toBeVisible()
    },
}

export const CeoOnly = {
    args: { leadership: LEADERSHIP.slice(0, 1) },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByRole('heading', { name: 'Directors' })).toBeNull()
    },
}
