import { expect, within } from 'storybook/test'
import RestockStocked from '@components/blocks/RestockStocked.astro'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/RestockStocked',
    component: RestockStocked,
    parameters: {
        docs: {
            description: {
                component: 'What a Market ops tab (`/market/ops/`) shows when there is nothing to bring. The slot takes one action, such as "Show all items".',
            },
        },
    },
    argTypes: {
        title: { control: 'text', description: 'What is stocked, in a few words.' },
    },
    args: { title: 'Amamake is fully stocked' },
    // The page owns this state.
    decorators: [(Story: () => string) => `<div x-data="{ stocked: false }">${Story()}</div>`],
}

export const Items = {
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Amamake is fully stocked')).toBeVisible()
    },
}

export const Contracts = {
    args: { title: 'Every fit is on contract' },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Every fit is on contract')).toBeVisible()
    },
}
