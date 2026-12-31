import { expect, waitFor, within } from 'storybook/test'
import DialogActions from '@components/blocks/DialogActions.astro'
import Button from '@components/blocks/Button.astro'

const button = (label: string, props: Record<string, unknown> = {}) => ({ component: Button, props: { size: 'sm', type: 'submit', ...props }, slots: { default: label } })

export default {
    title: 'Components/Overlays/DialogActions',
    component: DialogActions,
    parameters: {
        docs: {
            description: {
                component: [
                    'The row that ends a pop-up: the action on the right, in red on desktop, with a plain Cancel to its left. On phones the action is full width with Cancel under it. The colours and the order come from the dialog around it (`styles/components/_dialog.scss` and `_drawer.scss`).',
                    'The default slot is the action: a submit `Button`, or one marked `data-main`, that repeats the words that opened the pop-up ("Add moon" opens "Add moon"). Put a second, quieter action such as Reset in the `start` slot with the class `dialog-actions__start`: it sits at the left edge.',
                    'A pop-up that only informs has no row: it has the X. Cancel calls `close_dialog()`, so the row belongs inside a `DialogButton`, a `Dialog` or a partial of the site\'s modal.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        cancel: { control: 'text', description: 'The way out\'s words, when Cancel would read as the action itself ("Keep it"). `false` for none.' },
        phone_cancel: { control: 'boolean', description: '`false` leaves Cancel off phones, where the X above does the same.' },
    },
    args: {
        phone_cancel: true,
        slots: { default: button('Copy fleet') },
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const buttons = within(canvasElement).getAllByRole('button')
        await waitFor(() => expect(buttons[0]).toBeVisible())
        await expect(buttons.map((each) => each.textContent?.trim())).toEqual(['Cancel', 'Copy fleet'])
        // Enter in a field sends the form, never Cancel.
        await expect(buttons[0]).toHaveAttribute('type', 'button')
    },
}

export const KeepIt = {
    name: 'The action is itself a cancel',
    args: { cancel: 'Keep it', slots: { default: button('Cancel order') } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Keep it' })).toBeInTheDocument()
        await expect(within(canvasElement).queryByRole('button', { name: 'Cancel' })).toBeNull()
    },
}

export const WithoutCancel = {
    args: { cancel: false },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getAllByRole('button')).toHaveLength(1)
    },
}

export const CancelOnDesktopOnly = {
    name: 'Cancel on desktop only',
    args: { phone_cancel: false },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('[data-cancel]')).toHaveAttribute('data-desktop-only')
    },
}

export const WithReset = {
    name: 'A second action at the left edge',
    args: { slots: { start: button('Reset', { type: 'button', variant: 'tertiary', class: 'dialog-actions__start' }), default: button('Save') } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Reset' })).toHaveClass('dialog-actions__start')
    },
}
