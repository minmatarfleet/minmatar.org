import { expect, within } from 'storybook/test'
import CorporationFlyWithUs from '@components/blocks/CorporationFlyWithUs.astro'
import { corporation_page } from '../../../fixtures/features/corporation_page'

export default {
    title: 'Features/Corporations and tribes/CorporationFlyWithUs',
    component: CorporationFlyWithUs,
    parameters: {
        docs: {
            description: {
                component: "What a corporation asks for, with the way to apply, at the end of its About tab. The page leaves it out for a pilot who can't apply: a member, or one who is waiting for an answer.",
            },
        },
    },
    argTypes: {
        corporation: { control: 'object', description: 'CorporationInfo: name, requirements and usual answer time.' },
        apply_href: { control: 'text' },
    },
    args: { corporation: corporation_page(), apply_href: '/alliance/corporations/rattini-tribe/apply/' },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('link', { name: /Apply to/ })).toBeVisible()
        await expect(within(canvasElement).getByText('Usually answered in 1 day')).toBeVisible()
    },
}

export const NoAnswerTime = {
    args: { corporation: corporation_page({ application_process: null, requirements: [] }) },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByText(/Usually answered/)).toBeNull()
    },
}
