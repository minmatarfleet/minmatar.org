import { expect, userEvent, waitFor, within } from 'storybook/test'
import FilterLine from '@components/blocks/FilterLine.astro'
import FilterScope from '../../../components/FilterScope.astro'
import { order, rigs, views } from '../../../fixtures/filter_sets'

type Ctx = { canvasElement: HTMLElement }

const picked = (root: HTMLElement) => JSON.parse(within(root).getByTestId('picked').textContent || '{}')

export default {
    title: 'Components/Navigation/FilterLine',
    component: FilterLine,
    decorators: [FilterScope],
    parameters: {
        docs: {
            description: {
                component: [
                    'The one line above a list: search, the filters, menus at the right end, then sort. Every list uses it, so they all line up: parts are 44px high and 8px apart.',
                    'Describe the questions as `FilterSet`s over the page\'s own Alpine state. `filters` is the one row of chips; a second question is always a menu. Chips that don\'t fit become a menu by themselves.',
                    'On a phone the line is the search and one button. One question is its own button ("Frigate 18"); more are Filters, which opens them in a drawer whose button counts what is left (`show_text`, `matching`). When the table\'s headings sort on a desktop, pass `sort_in="drawer"`.',
                    'Switching between views, such as Basic and Advanced, isn\'t a filter: that is `ChipGroup` `views`, on a line of its own.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        id: { control: 'text', description: 'Unique on the page.' },
        search: { control: 'object', description: 'The search\'s accessible name and its input\'s attributes. A `search` slot takes a component instead.' },
        filters: { control: 'object', description: 'The one row of chips (`FilterSet`).' },
        menus: { control: 'object', description: 'Every other question (`FilterSet[]`).' },
        sort: { control: 'object', description: 'The sort (`FilterSet`).' },
        sort_in: { control: 'inline-radio', options: ['line', 'drawer'], description: '`drawer` when the table\'s headings sort on a desktop.' },
        filters_show: { control: 'text', description: 'Alpine: false while the filters don\'t apply.' },
        show_text: { control: 'text', description: 'Alpine: the words of the drawer\'s button.' },
        matching: { control: 'text', description: 'Alpine: how many rows match.' },
    },
    args: {
        id: 'story-line',
        search: { label: 'Search locations', 'x-model': 'q' },
        filters: views,
        menus: [rigs],
        sort: order,
        show_text: "'Show ' + matching + ' locations'",
    },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.type(canvas.getByRole('searchbox', { name: 'Search locations' }), 'amo')
        await waitFor(() => expect(picked(canvasElement).q).toBe('amo'))
        const group = canvasElement.querySelector('.filter-line__row') as HTMLElement
        await userEvent.click(within(group).getByRole('radio', { name: /Production/, hidden: true }))
        await waitFor(() => expect(picked(canvasElement).view).toBe('production'))
    },
}

export const OneFilter = {
    name: 'One filter',
    args: { menus: [], sort: undefined },
    play: async ({ canvasElement }: Ctx) => {
        // On a phone the only filter is its own button.
        const button = canvasElement.querySelector('.filter-line__button') as HTMLElement
        await waitFor(() => expect(button).toHaveTextContent('All locations'))
    },
}

export const SearchOnly = {
    name: 'Search only',
    args: { filters: undefined, menus: [], sort: undefined },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('searchbox')).toBeVisible()
        await expect(canvasElement.querySelector('.filter-line__button')).toBeNull()
    },
}

export const WithAButton = {
    name: 'With a button',
    args: { menus: [], sort: undefined, slots: { end: '<button type="button">Add a location</button>' } },
    play: async ({ canvasElement }: Ctx) => {
        // What isn't a filter is at the end of the line, under it on a phone.
        const button = within(canvasElement).getByRole('button', { name: 'Add a location' })
        const search = within(canvasElement).getByRole('searchbox')
        await waitFor(() => expect(button.closest('.filter-line')).toBe(search.closest('.filter-line')))
    },
}
