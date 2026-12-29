import { expect, within } from 'storybook/test'
import CorporationFlyWithUs from '@components/blocks/CorporationFlyWithUs.astro'
import { corporation_page } from '../../../fixtures/features/corporation_page'

export default {
    title: 'Features/Corporations and tribes/CorporationFlyWithUs',
    component: CorporationFlyWithUs,
    parameters: {
        docs: {
            description: {
                component: "What a corporation asks for, and how soon it answers, at the end of its About tab. The page leaves it out for a pilot who can't apply: a member, or one who is waiting for an answer.",
            },
        },
    },
    argTypes: {
        corporation: { control: 'object', description: 'CorporationInfo: name, requirements and usual answer time.' },
    },
    args: { corporation: corporation_page() },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'Fly with us' })).toBeVisible()
        await expect(within(canvasElement).getByText('Usually answered in 1 day')).toBeVisible()
    },
}

export const NoAnswerTime = {
    args: { corporation: corporation_page({ application_process: null }) },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByText(/Usually answered/)).toBeNull()
    },
}
