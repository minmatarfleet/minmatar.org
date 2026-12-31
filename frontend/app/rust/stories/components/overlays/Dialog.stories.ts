import { expect, waitFor, within } from 'storybook/test'
import Dialog from '@components/blocks/Dialog.astro'
import Button from '@components/blocks/Button.astro'
import DialogActions from '@components/blocks/DialogActions.astro'

export default {
    title: 'Components/Overlays/Dialog',
    component: Dialog,
    parameters: {
        docs: {
            story: { inline: false, height: '26rem' },
            description: {
                component: [
                    'The box every pop-up is drawn in: a title row with the X, one of three widths, solid, with the page behind it dimmed. It has no open/close logic of its own. `DialogButton`, `AlertDialog`, `ConfirmDialog` and `Modal` wrap it and add the `open` class, `aria-hidden`, the focus trap and the backdrop.',
                    'Use it directly only to build a new overlay. The X calls `close_dialog()` on the enclosing Alpine scope, so the wrapper must define that function. The look is not up to the caller: pick a `width`, start the content with a heading (it becomes the title beside the X, at the one title size), and end a form with `DialogActions`. A dialog that only informs has no button, it has the X.',
                    'On a phone (48rem and below) it is a drawer from the bottom edge: full width, as tall as its content, over a dimmed page. The title row stays put while the content scrolls, and the buttons at the end go full width with Cancel under the main one. A dialog without a heading passes `dialog_title`.',
                ].join('\n\n'),
            },
        },
        // The dialog is `position: fixed`: each story gets a frame of its own, tall enough to show it.
        layout: 'fullscreen',
    },
    argTypes: {
        width: { control: 'radio', options: ['small', 'medium', 'large'], description: 'Desktop: `small` (512px) for a question or a few fields, `medium` (704px) for a form, `large` (960px) for a table or two columns.' },
        dialog_title: { control: 'text', description: 'The words beside the X, for a dialog without a heading.' },
        class: { control: 'text', description: 'Extra classes. The dialog is invisible until it has the `open` class, which the wrapper components toggle; the stories pass `open` so it shows.' },
    },
    args: {
        class: 'open',
        width: 'medium',
        slots: {
            header: '<h3>Join Rifter Fleet Friday</h3>',
            default: '<p>Undock from Amamake at 19:00 EVE. Fit: Rifter, Fleet Rifter (Armor). Comms in the fleet voice channel.</p>',
            footer: { component: DialogActions, slots: { default: [
                { component: Button, props: { size: 'sm', type: 'submit' }, slots: { default: 'Join fleet' } },
            ] } },
        },
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const dialog = within(canvasElement).getByRole('dialog')
        await expect(dialog).toHaveAttribute('data-width', 'medium')
        await waitFor(() => expect(within(dialog).getByRole('heading', { name: 'Join Rifter Fleet Friday' })).toBeVisible())
        await waitFor(() => expect(within(dialog).getByText(/Undock from Amamake/)).toBeVisible())
        await waitFor(() => expect(within(dialog).getByRole('button', { name: 'Join fleet' })).toBeVisible())
        // The page behind it is dimmed.
        await expect(canvasElement.querySelector('.dialog-dim')).not.toBeNull()
    },
}

export const CloseButtonHasAccessibleName = {
    name: 'The X has an accessible name',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        // An icon only: its name comes from aria-label.
        await expect(canvasElement.querySelector('.dialog-close') as HTMLElement).toHaveAttribute('aria-label', 'Close')
    },
}

export const Small = {
    args: { width: 'small', slots: { default: '<h3>Join Rifter Fleet Friday?</h3><p>Pilots see you on the roster.</p>' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('dialog')).toHaveAttribute('data-width', 'small')
    },
}

export const Large = {
    args: { width: 'large' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('dialog')).toHaveAttribute('data-width', 'large')
    },
}

export const OnlyInforms = {
    name: 'Only informs: the X and no button',
    args: { width: 'small', slots: { default: '<h3>Fleet history</h3><p>24 pilots, 61 kills.</p>' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const dialog = within(canvasElement).getByRole('dialog')
        await waitFor(() => expect(within(dialog).getByText(/24 pilots/)).toBeVisible())
        await expect(within(dialog).getAllByRole('button')).toHaveLength(1)
    },
}

export const WithoutHeading = {
    name: 'dialog_title names a dialog without a heading',
    args: {
        dialog_title: 'Find a character',
        slots: { default: '<p>Rifter Fleet Friday</p>' },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const title = canvasElement.querySelector('.dialog-bar__title') as HTMLElement
        await expect(title.textContent).toBe('Find a character')
    },
}
