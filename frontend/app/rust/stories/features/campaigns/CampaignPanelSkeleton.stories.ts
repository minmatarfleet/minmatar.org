import { expect } from 'storybook/test'
import CampaignPanelSkeleton from '@components/blocks/CampaignPanelSkeleton.astro'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignPanelSkeleton',
    component: CampaignPanelSkeleton,
    parameters: {
        docs: {
            description: {
                component: 'The loading state of a campaign tab whose list arrives with htmx (Timers, Fleets, People): rows the size of the real ones, so the panel does not jump when the list swaps in. Screen readers hear `label`.',
            },
        },
    },
    argTypes: {
        label: { control: 'text', description: 'What is loading, for screen readers.' },
        rows: { control: 'number', description: 'How many placeholder rows.' },
    },
    args: { label: 'Loading timers', rows: 4 },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.querySelectorAll('.campaign-skeleton__row')).toHaveLength(4)
        await expect(canvasElement.querySelector('[aria-busy="true"]')).toHaveTextContent('Loading timers')
    },
}

export const Six = {
    args: { rows: 6, label: 'Loading fleet history' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.querySelectorAll('.campaign-skeleton__row')).toHaveLength(6)
    },
}
