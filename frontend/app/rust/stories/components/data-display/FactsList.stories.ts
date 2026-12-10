
import { expect, within } from 'storybook/test'
import FactsList from '@components/blocks/FactsList.astro'

export default {
    title: 'Components/Data display/FactsList',
    component: FactsList,
    parameters: {
        docs: {
            description: {
                component: 'A two-column key/value list (`<dl>`): muted labels on the left, bold right-aligned values with tabular numbers on the right. Pass `<dt>` and `<dd>` pairs in the default slot; a `<dd>` can hold rich content (an icon and a name, a tag). Use it for a short block of facts inside a panel, such as the application activity panel or member insights; use DataGrid or DataTable for rows of records. Extra attributes and `class` go on the `<dl>`.',
            },
        },
    },
    args: {
        slots: {
            default: [
                '<dt>Solo</dt><dd>12</dd>',
                '<dt>Small gang</dt><dd>34</dd>',
                '<dt>Fleet</dt><dd>1,208</dd>',
                '<dt>Last active</dt><dd>3 days ago</dd>',
            ].join(''),
        },
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelector('dl.facts-list')).toBeTruthy()
        await expect(canvas.getAllByRole('term').map((term) => term.textContent)).toEqual(['Solo', 'Small gang', 'Fleet', 'Last active'])
        await expect(canvas.getAllByRole('definition').map((value) => value.textContent)).toEqual(['12', '34', '1,208', '3 days ago'])
    },
}

export const TwoColumns = {
    name: 'Two columns: values right of their labels',
    tags: ['browser'],
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const label = canvas.getByText('Fleet').getBoundingClientRect()
        const value_element = canvas.getByText('1,208')
        const value = value_element.getBoundingClientRect()
        await expect(Math.abs(label.top - value.top)).toBeLessThan(4)
        await expect(value.left).toBeGreaterThan(label.right)
        await expect(getComputedStyle(value_element).textAlign).toBe('end')
    },
}

export const RichValue = {
    name: 'Rich value (icon and name)',
    args: {
        slots: {
            default: [
                '<dt>Most flown ship</dt>',
                '<dd><span data-testid="icon" aria-hidden="true">▲</span> <span>Omen</span></dd>',
                '<dt>Usually flies in</dt><dd>Placid · Lowsec</dd>',
            ].join(''),
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const value = canvas.getAllByRole('definition')[0]
        await expect(within(value).getByTestId('icon')).toBeTruthy()
        await expect(within(value).getByText('Omen')).toBeTruthy()
        await expect(canvas.getAllByRole('term')).toHaveLength(2)
    },
}

export const LongLabels = {
    name: 'Long labels wrap, values stay inside',
    tags: ['browser'],
    args: {
        style: 'inline-size: calc(var(--space-3xl) * 3)',
        slots: {
            default: [
                '<dt>Characters whose login has lapsed in the last ninety days</dt><dd>2</dd>',
                '<dt>Data refreshed</dt><dd>Yesterday</dd>',
            ].join(''),
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const list = canvasElement.querySelector('dl') as HTMLElement
        const canvas = within(canvasElement)
        const label = canvas.getByText(/login has lapsed/)
        const value = canvas.getByText('2')
        // The label wraps onto several lines instead of pushing the value out
        // (grid cells stretch to the row, so compare with the line height).
        const line_height = parseFloat(getComputedStyle(label).lineHeight) || parseFloat(getComputedStyle(label).fontSize) * 1.2
        await expect(label.getBoundingClientRect().height).toBeGreaterThan(line_height * 1.5)
        await expect(list.scrollWidth).toBeLessThanOrEqual(list.clientWidth)
        await expect(value.getBoundingClientRect().right).toBeLessThanOrEqual(list.getBoundingClientRect().right + 1)
    },
}

export const PassthroughAttributes = {
    name: 'Passthrough attributes and class',
    args: { 'data-testid': 'facts', class: 'w-full', 'aria-label': 'Kill breakdown' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const list = within(canvasElement).getByTestId('facts')
        await expect(list.tagName).toBe('DL')
        await expect(list).toHaveClass('facts-list')
        await expect(list).toHaveClass('w-full')
        await expect(list).toHaveAttribute('aria-label', 'Kill breakdown')
    },
}
