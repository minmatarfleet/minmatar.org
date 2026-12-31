import { expect, userEvent, waitFor, within } from 'storybook/test'
import Toast from '@components/blocks/Toast.astro'
import { add_toast, TOAST_EVENT, type ToastMessage } from '@helpers/toast'
import { EVE } from '../../_controls'

// The component's own script does this on the site; a story renders without it.
;(globalThis as any).add_toast = add_toast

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
                    'It leaves after five seconds, and waits while it is pointed at or has the focus. `tone: \'failed\'` is red and stays until it is closed. Two show at most, the newest at the bottom. It may carry up to three portraits and one link.',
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
