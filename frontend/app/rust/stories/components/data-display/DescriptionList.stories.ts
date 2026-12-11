import { expect, within } from 'storybook/test'
import DescriptionList from '@components/blocks/DescriptionList.astro'
import { radio_control, space_control } from '../../_controls'

const pairs = (items: [string, string][]) => items.map(([label, value]) => `<dt>${label}</dt><dd>${value}</dd>`).join('')
const wrapped_pairs = (items: [string, string][]) => items.map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`).join('')

const kills: [string, string][] = [['Solo', '12'], ['Small gang', '34'], ['Fleet', '1,208'], ['Last active', '3 days ago']]
const fleet: [string, string][] = [['Form-up', 'Amamake'], ['Doctrine', 'PHOONS']]
const long_pairs: [string, string][] = [
    ['Characters whose login has lapsed in the last ninety days', 'Vherokior Tribe Logistics Reserve, Auga and Amamake'],
    ['Form-up', 'Amamake - Minmatar Fleet Headquarters and Freeport Tatara'],
    ['Doctrine', 'Supercalifragilisticexpialidocious_Unbroken_Doctrine_Name_0123456789'],
    ['Data refreshed', 'Yesterday'],
]

// A phone: the 390px the site is checked at.
const phone = (Story: () => string) => `<div data-testid="phone" style="inline-size: 390px; max-inline-size: 100%">${Story()}</div>`

// Nothing in the list is wider than the phone, and the page doesn't scroll sideways.
const expect_fits = async (canvasElement: HTMLElement) => {
    const frame = within(canvasElement).getByTestId('phone')
    const list = frame.querySelector('dl') as HTMLElement
    const right = frame.getBoundingClientRect().right
    await expect(frame.getBoundingClientRect().width).toBeLessThanOrEqual(390)
    await expect(list.scrollWidth).toBeLessThanOrEqual(list.clientWidth)
    for (const element of list.querySelectorAll<HTMLElement>('dt, dd')) {
        await expect(element.getBoundingClientRect().right).toBeLessThanOrEqual(right + 1)
        await expect(element.scrollWidth).toBeLessThanOrEqual(element.clientWidth + 1)
    }
}

export default {
    title: 'Components/Data display/DescriptionList',
    component: DescriptionList,
    parameters: {
        docs: {
            description: {
                component: 'The label/value list (`<dl>`) for a short block of facts about one thing: a pilot\'s kill counts, a fleet\'s form-up and doctrine, an order\'s totals. Pass `<dt>` and `<dd>` pairs in the default slot; a `<dd>` can hold rich content (an icon and a name, a tag). `layout="inline"` (the default) is one pair per row, a muted label on the left and its bold, right-aligned value with tabular numbers on the right. `layout="stacked"` puts each label over its value and the pairs side by side in `columns`; wrap each pair in a `<div>` there. Long labels and values wrap inside the list in both. Use it instead of writing a `<dl>` by hand; use StatCard for one big number, and DataGrid or DataTable for rows of records. Extra attributes and `class` go on the `<dl>`.',
            },
        },
    },
    argTypes: {
        layout: radio_control(['inline', 'stacked'], 'Value right of its label, one pair per row; or label over its value, the pairs side by side.'),
        columns: { control: { type: 'number', min: 1, max: 6 }, description: 'How many pairs share a row in the stacked layout.' },
        gap: space_control('Space between pairs. `0` when the caller draws its own dividers.'),
    },
    args: {
        layout: 'inline',
        columns: 2,
        slots: { default: pairs(kills) },
    },
}

export const Default = {
    name: 'Inline (default)',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const list = canvasElement.querySelector('dl') as HTMLElement
        await expect(list).toHaveClass('description-list')
        await expect(list).toHaveClass('description-list--inline')
        await expect(canvas.getAllByRole('term').map((term) => term.textContent)).toEqual(['Solo', 'Small gang', 'Fleet', 'Last active'])
        await expect(canvas.getAllByRole('definition').map((value) => value.textContent)).toEqual(['12', '34', '1,208', '3 days ago'])
        await expect(list.getAttribute('style')).not.toMatch(/undefined/)
    },
}

export const InlineLayout = {
    name: 'Inline: values right of their labels',
    tags: ['browser'],
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const label = canvas.getByText('Fleet').getBoundingClientRect()
        const value_element = canvas.getByText('1,208')
        const value = value_element.getBoundingClientRect()
        const list = (canvasElement.querySelector('dl') as HTMLElement).getBoundingClientRect()
        await expect(Math.abs(label.top - value.top)).toBeLessThan(4)
        await expect(value.left).toBeGreaterThan(label.right)
        await expect(Math.abs(value.right - list.right)).toBeLessThan(1)
        await expect(getComputedStyle(value_element).textAlign).toBe('end')
    },
}

export const InlineWrappedPairs = {
    name: 'Inline: pairs wrapped in a div lay out the same',
    tags: ['browser'],
    args: { slots: { default: wrapped_pairs(kills) } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const label = canvas.getByText('Fleet').getBoundingClientRect()
        const value = canvas.getByText('1,208').getBoundingClientRect()
        await expect(Math.abs(label.top - value.top)).toBeLessThan(4)
        await expect(value.left).toBeGreaterThan(label.right)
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

export const Stacked = {
    name: 'Stacked: label over value, two columns',
    args: { layout: 'stacked', slots: { default: wrapped_pairs(fleet) } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const list = canvasElement.querySelector('dl') as HTMLElement
        await expect(list).toHaveClass('description-list--stacked')
        await expect(list).not.toHaveClass('description-list--inline')
        await expect(list.getAttribute('style')).toMatch(/--description_list_columns:\s*2/)
        await expect(canvas.getAllByRole('term').map((term) => term.textContent)).toEqual(['Form-up', 'Doctrine'])
        await expect(canvas.getAllByRole('definition').map((value) => value.textContent)).toEqual(['Amamake', 'PHOONS'])
    },
}

export const StackedLayout = {
    name: 'Stacked: pairs side by side',
    tags: ['browser'],
    args: { layout: 'stacked', slots: { default: wrapped_pairs(fleet) } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const label = canvas.getByText('Form-up').getBoundingClientRect()
        const value_element = canvas.getByText('Amamake')
        const value = value_element.getBoundingClientRect()
        const second_label = canvas.getByText('Doctrine').getBoundingClientRect()
        // The value sits under its label, flush left with it.
        await expect(value.top).toBeGreaterThanOrEqual(label.bottom)
        await expect(Math.abs(value.left - label.left)).toBeLessThan(1)
        await expect(getComputedStyle(value_element).textAlign).not.toBe('end')
        // The second pair is beside the first, on the same row.
        await expect(Math.abs(second_label.top - label.top)).toBeLessThan(1)
        await expect(second_label.left).toBeGreaterThan(label.right)
    },
}

export const StackedColumns = {
    name: 'Stacked: four columns',
    tags: ['browser'],
    args: {
        layout: 'stacked',
        columns: 4,
        slots: { default: wrapped_pairs([['LP bought', '1,250,000'], ['ISK paid', '1.1B'], ['Orders paid', '48'], ['Median time to pay', '3h 12m'], ['Open orders', '6']]) },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const list = canvasElement.querySelector('dl') as HTMLElement
        const tops = Array.from(list.querySelectorAll(':scope > div')).map((item) => Math.round(item.getBoundingClientRect().top))
        await expect(list.getAttribute('style')).toMatch(/--description_list_columns:\s*4/)
        // Four on the first row, the fifth wraps under the first.
        await expect(new Set(tops.slice(0, 4)).size).toBe(1)
        await expect(tops[4]).toBeGreaterThan(tops[0])
    },
}

export const StackedNoGap = {
    name: 'Stacked: no gap, for a caller\'s own dividers',
    args: { layout: 'stacked', gap: '0', slots: { default: wrapped_pairs(fleet) } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const list = canvasElement.querySelector('dl') as HTMLElement
        await expect(list.getAttribute('style')).toMatch(/--description_list_gap:\s*0/)
    },
}

export const InlineLongAtPhoneWidth = {
    name: 'Inline: long labels and values at 390px',
    tags: ['browser'],
    decorators: [phone],
    args: { slots: { default: pairs(long_pairs) } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const label = within(canvasElement).getByText(/login has lapsed/)
        // The label wraps onto several lines instead of pushing the value out
        // (grid cells stretch to the row, so compare with the line height).
        const line_height = parseFloat(getComputedStyle(label).lineHeight) || parseFloat(getComputedStyle(label).fontSize) * 1.2
        const range = document.createRange()
        range.selectNodeContents(label)
        await expect(range.getBoundingClientRect().height).toBeGreaterThan(line_height * 1.5)
        await expect_fits(canvasElement)
    },
}

export const StackedLongAtPhoneWidth = {
    name: 'Stacked: long labels and values at 390px',
    tags: ['browser'],
    decorators: [phone],
    args: { layout: 'stacked', slots: { default: wrapped_pairs(long_pairs) } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const first = canvas.getByText(/login has lapsed/).getBoundingClientRect()
        const second = canvas.getByText('Form-up').getBoundingClientRect()
        // Still two columns at phone width, each half the list.
        await expect(Math.abs(first.top - second.top)).toBeLessThan(1)
        await expect(second.left).toBeGreaterThan(first.left)
        await expect_fits(canvasElement)
    },
}

export const PassthroughAttributes = {
    name: 'Passthrough attributes, class and style',
    args: { 'data-testid': 'facts', class: 'w-full', 'aria-label': 'Kill breakdown', style: 'max-inline-size: 100%' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const list = within(canvasElement).getByTestId('facts')
        await expect(list.tagName).toBe('DL')
        await expect(list).toHaveClass('description-list')
        await expect(list).toHaveClass('w-full')
        await expect(list).toHaveAttribute('aria-label', 'Kill breakdown')
        // The caller's style is kept beside the list's own custom properties.
        await expect(list.getAttribute('style')).toMatch(/max-inline-size:\s*100%/)
        await expect(list.getAttribute('style')).toMatch(/--description_list_gap:/)
        await expect(list.getAttribute('style')).not.toMatch(/undefined/)
    },
}
