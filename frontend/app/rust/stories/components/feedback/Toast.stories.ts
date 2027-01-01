import { expect, userEvent, waitFor, within } from 'storybook/test'
import Toast from '@components/blocks/Toast.astro'
import { add_toast, carried_toasts, carry_toasts, toast_place, TOAST_EVENT, type ToastMessage } from '@helpers/toast'
import { EVE } from '../../_controls'

// The component's own script does this on the site; a story renders without it.
;(globalThis as any).toasts = { add: add_toast, carry: carry_toasts, carried: carried_toasts, place: toast_place }

const show = (message: ToastMessage) => window.dispatchEvent(new CustomEvent(TOAST_EVENT, { detail: message }))
const portrait = `https://images.evetech.net/characters/${EVE.character_id}/portrait?size=64`

export default {
    title: 'Components/Feedback/Toast',
    component: Toast,
    parameters: {
        docs: {
            description: {
                component: [
                    'The one message that says an action is done. `Viewport` renders it once, so a page never does: a partial sends `HX-Trigger: toast_trigger({ text })` and Alpine sends `$dispatch(\'toast:show\', { text })` (`helpers/toast.ts`).',
                    'It leaves after five seconds, and waits while it is pointed at or has the focus. `tone: \'failed\'` is red and stays until it is closed. Two show at most, the newest at the bottom. It may carry up to three portraits, and one link or one button (`action`): Undo posts to its `url`, Try again runs on the page.',
                    'It stands inside a native dialog that is open, and above the buttons of a phone drawer. What is still on screen shows on the next page too, so send it before you open one.',
                    'Copying uses `copy_text(text, said)` or `ClipboardButton`; a new copy takes the place of the last one.',
                    'What failed in a form is said in the form, and a decision is a dialog.',
                ].join('\n\n'),
            },
        },
        rust: { allow_empty: true },
    },
    argTypes: {},
    args: {},
}

export const Done = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await waitFor(() => {
            if (!canvas.queryByText('Invite link copied')) show({ text: 'Invite link copied' })
            expect(canvas.getByText('Invite link copied')).toBeVisible()
        })
        await waitFor(() => expect(canvas.getByRole('status')).toBeVisible())
    },
}

export const WithPortraitsAndLink = {
    name: 'With portraits and a link',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await waitFor(() => {
            if (!canvas.queryByText('3 invited'))
                show({ text: '3 invited', portraits: [portrait, portrait, portrait], link: { label: 'View', href: '#' } })
            expect(canvas.getByText('3 invited')).toBeVisible()
        })
        await expect(canvas.getByRole('link', { name: 'View' })).toBeVisible()
        await expect(canvasElement.querySelectorAll('.toasts__toast img').length).toBe(3)
    },
}

export const Failed = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const text = 'The invite wasn’t withdrawn. Try again.'
        await waitFor(() => {
            if (!canvas.queryByText(text)) show({ text, tone: 'failed' })
            expect(canvas.getByRole('alert')).toBeVisible()
        })
        await userEvent.click(canvas.getByRole('button', { name: 'Close' }))
        await waitFor(() => expect(canvas.queryByText(text)).toBeNull())
        show({ text, tone: 'failed' })
        // It fades in.
        await waitFor(() => expect(canvas.getByRole('alert')).toBeVisible())
    },
}

export const WithUndo = {
    name: 'With Undo',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await waitFor(() => {
            if (!canvas.queryByText('Tackle Slasher retired'))
                show({ text: 'Tackle Slasher retired', action: { label: 'Undo', url: '/partials/none/', failed: 'Tackle Slasher is still retired' } })
            expect(canvas.getByText('Tackle Slasher retired')).toBeVisible()
        })
        await expect(canvas.getByRole('button', { name: 'Undo' })).toBeVisible()
    },
}

export const TryAgain = {
    name: 'Failed, with Try again',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        let pressed = 0
        await waitFor(() => {
            if (!canvas.queryByText('Your ships weren’t saved'))
                show({ text: 'Your ships weren’t saved', tone: 'failed', action: { label: 'Try again', run: () => { pressed++ } } })
            expect(canvas.getByRole('button', { name: 'Try again' })).toBeVisible()
        })
        await userEvent.click(canvas.getByRole('button', { name: 'Try again' }))
        await waitFor(() => expect(canvas.queryByText('Your ships weren’t saved')).toBeNull())
        await expect(pressed).toBe(1)
    },
}

export const Copies = {
    name: 'A new copy takes the last one’s place',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await waitFor(() => {
            if (!canvas.queryByText('AC Wolf copied')) show({ text: 'AC Wolf copied', key: 'copy' })
            expect(canvas.getByText('AC Wolf copied')).toBeVisible()
        })
        show({ text: 'Link copied', key: 'copy' })
        await waitFor(() => expect(canvas.getByText('Link copied')).toBeVisible())
        await expect(canvas.queryByText('AC Wolf copied')).toBeNull()
    },
}
