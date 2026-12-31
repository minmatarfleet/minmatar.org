import { expect, screen, userEvent, waitFor, within } from 'storybook/test'
import FilterMenu from '@components/blocks/FilterMenu.astro'
import FilterScope from '../../../components/FilterScope.astro'
import { order, rigs, views } from '../../../fixtures/filter_sets'

type Ctx = { canvasElement: HTMLElement }

const picked = (root: HTMLElement) => JSON.parse(within(root).getByTestId('picked').textContent || '{}')

export default {
    title: 'Components/Navigation/FilterMenu',
    component: FilterMenu,
    decorators: [FilterScope],
    parameters: {
        docs: {
            description: {
                component: [
                    'A filter that opens a menu of choices. Its button looks like the `FilterChip`s beside it: gold, and filled once something is picked. `FilterLine` puts it at the right end of the line; use it alone only where a list has no other filter.',
                    'The pick lives in the page\'s own Alpine state, named by the `FilterSet`\'s `model`. Ticks (`multiple`) apply at once, and Clear shows while something is ticked. A single choice closes the menu and the button then says what is picked.',
                    'With `counts`, an Alpine object of live numbers, a choice that would match nothing is left out. Focus moves into the open menu and Escape brings it back.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        set: { control: 'object', description: 'The question: its words, choices and the Alpine property (`FilterSet`).' },
        id: { control: 'text', description: 'The list\'s id, which names the radios.' },
        neutral: { control: 'boolean', description: 'A plain outline, for a sort menu, which hides nothing.' },
        align: { control: 'inline-radio', options: ['start', 'end'], description: 'The edge the open menu shares with its button.' },
    },
    args: { id: 'story', set: rigs },
}

export const Ticks = {
    play: async ({ canvasElement }: Ctx) => {
        const button = within(canvasElement).getByRole('button', { name: /^Rigs/ })
        await expect(button).not.toHaveClass('is-active')
        await userEvent.click(button)
        await userEvent.click(await screen.findByRole('checkbox', { name: /Subcapitals/ }))
        await userEvent.click(screen.getByRole('checkbox', { name: /Research/ }))
        await waitFor(() => expect(picked(canvasElement).rigs).toEqual(['subcap', 'research']))
        await expect(button).toHaveClass('is-active')
        await expect(button).toHaveTextContent(/Rigs\s*2/)
        await userEvent.click(await screen.findByRole('button', { name: 'Clear' }))
        await waitFor(() => expect(picked(canvasElement).rigs).toEqual([]))
        await expect(button).not.toHaveClass('is-active')
    },
}

export const OneChoice = {
    name: 'One choice',
    args: { set: views, align: 'start' },
    play: async ({ canvasElement }: Ctx) => {
        const button = within(canvasElement).getByRole('button', { name: /^All locations/ })
        await userEvent.click(button)
        await userEvent.click(await screen.findByRole('radio', { name: /Staging/ }))
        await waitFor(() => expect(button).toHaveTextContent(/Staging\s*2/))
        await expect(button).toHaveClass('is-active')
    },
}

export const Sort = {
    args: { set: order, neutral: true },
    play: async ({ canvasElement }: Ctx) => {
        const button = within(canvasElement).getByRole('button', { name: /Sort by\s*Newest/ })
        await userEvent.click(button)
        await userEvent.click(await screen.findByRole('radio', { name: 'Name' }))
        await waitFor(() => expect(button).toHaveTextContent(/Name/))
        await expect(button).not.toHaveClass('is-active')
    },
}
