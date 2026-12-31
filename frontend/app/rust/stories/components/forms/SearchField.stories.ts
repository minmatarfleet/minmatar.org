import { expect, fn, userEvent, waitFor, within } from 'storybook/test'
import SearchField from '@components/blocks/SearchField.astro'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Components/Forms/SearchField',
    component: SearchField,
    parameters: {
        docs: {
            description: {
                component: [
                    'The search of a list: the icon, "Search" and an X once something is typed, 44px high like the filters beside it. `FilterLine` draws it at the start of the line; use it alone when a list has nothing else to filter.',
                    'Attributes (`x-model`, `name`, `hx-*`) go to the input. The X empties the field and sends the same `input` event as typing, so listen for `input`, not `keyup`.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        label: { control: 'text', description: 'What it searches, for screen readers.' },
        value: { control: 'text', description: 'What it opens with.' },
    },
    args: { label: 'Search ships' },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const field = within(canvasElement).getByRole('searchbox', { name: 'Search ships' })
        await expect(field).toHaveAttribute('placeholder', 'Search')
    },
}

export const Typed = {
    args: { value: 'navy' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const field = canvas.getByRole('searchbox') as HTMLInputElement
        const heard = fn()
        canvasElement.addEventListener('input', () => heard(field.value))
        await userEvent.click(canvas.getByRole('button', { name: 'Clear text' }))
        await waitFor(() => expect(field.value).toBe(''))
        await expect(heard).toHaveBeenCalledWith('')
        await expect(field).toHaveFocus()
    },
}

export const InAForm = {
    name: 'In a form',
    args: { name: 'q', id: 'pilots-search', label: 'Search pilots' },
    play: async ({ canvasElement }: Ctx) => {
        const field = within(canvasElement).getByRole('searchbox', { name: 'Search pilots' })
        await userEvent.type(field, 'bear')
        await expect(field).toHaveValue('bear')
        await expect(field).toHaveAttribute('name', 'q')
    },
}
