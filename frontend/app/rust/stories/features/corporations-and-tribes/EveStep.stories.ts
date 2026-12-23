import { expect, within } from 'storybook/test'
import EveStep from '@components/blocks/associates/EveStep.astro'

export default {
    title: 'Features/Corporations and tribes/EveStep',
    component: EveStep,
    parameters: {
        docs: { description: { component: 'One thing to do in the EVE client: what it is, the menu it is under, and what to press there.' } },
    },
    argTypes: {
        title: { control: 'text' },
        menu: { control: 'object', description: 'The windows and tabs that lead there, in order.' },
        line: { control: 'text' },
        number: { control: 'number', description: 'Its place in a list of steps.' },
    },
    args: {
        title: 'Apply to Associates',
        menu: ['Corporation', 'Alliances', 'All Alliances'],
        line: 'Right-click Minmatar Fleet Associates, then Apply to Join.',
        number: 2,
    },
}

export const Numbered = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'Apply to Associates' })).toBeVisible()
        await expect(within(canvasElement).getByText('All Alliances')).toBeVisible()
    },
}

export const NoMenu = {
    args: { title: 'Own no structures', menu: [], line: 'Transfer or unanchor any you have.', number: undefined },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('.eve-step__number')).toBeNull()
    },
}
