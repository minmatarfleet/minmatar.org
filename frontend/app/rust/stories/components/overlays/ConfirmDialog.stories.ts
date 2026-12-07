import { expect, fn, screen, userEvent, waitFor, within } from 'storybook/test'
import ConfirmDialog from '@components/blocks/ConfirmDialog.astro'
import PageScope from '../../../components/PageScope.astro'

// happy-dom (the vitest DOM) returns the server-rendered value from `getAttribute`/`classList` for attributes
// Alpine rebinds; the live attribute list is right there and in the browser.
const attr = (el: Element, name: string) => Array.from(el.attributes).find((a) => a.name === name)?.value

// Opens the dialog the way pages do: on the Alpine scope the layout puts on <body>. Resolves true/false.
const scope = (canvasElement: HTMLElement) => (window as any).Alpine.$data(canvasElement.querySelector('[data-page-scope]'))
const show = (canvasElement: HTMLElement, args: Record<string, unknown>) =>
    scope(canvasElement).show_confirm_dialog(args) as Promise<boolean>

const DOCTRINE = {
    title: 'Retire Rifter Fleet?',
    content: 'Pilots will no longer see Rifter Fleet in the doctrine list. Fleets that use it keep it.',
    accept_label: 'Retire doctrine',
    cancel_label: 'Keep doctrine',
}

export default {
    title: 'Components/Overlays/ConfirmDialog',
    component: ConfirmDialog,
    decorators: [PageScope],
    parameters: {
        docs: {
            description: {
                component: [
                    'The site-wide confirmation: one instance in the page layout, driven by `show_confirm_dialog({ title, content, accept_label, cancel_label, partial, accept_disabled, hx })` on the body\'s Alpine scope. The returned promise resolves `true` on accept and `false` on cancel, the backdrop, Escape or the corner button.',
                    'Both buttons say what they do: `accept_label` is a verb ("Start fleet", "Accept application") and `cancel_label` what staying put means ("Keep pilot", "Cancel"). There is no Yes/No default: without the labels (or the title) the call rejects and nothing opens. The `content` names the target and what changes.',
                    'For an action that removes, ends or cannot be undone use `DestructiveConfirm` (or `show_destructive_confirm({ action_label, target, consequence })`), which opens this dialog with the red accept button, the target, the consequence and an optional type-to-confirm field. An hx-* element asks first with `confirm_attributes()` from `@helpers/confirm_dialog`, never the browser\'s `hx-confirm`.',
                    'The accept button is `green` (red for a destructive one) and cancel the quiet outline, so the two never look alike. On a phone the buttons stack full width. It has no props: it needs the `confirm_dialog_*` state (`ConfirmDialogXData`); the stories use the `PageScope` decorator, which provides the same state the page layout does.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {},
    args: {},
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(screen.getByRole('dialog', { hidden: true })).toHaveAttribute('aria-hidden', 'true')
        await expect(canvas.queryByRole('dialog')).toBeNull()

        show(canvasElement, DOCTRINE)
        const open = await canvas.findByRole('dialog', { name: DOCTRINE.title })
        await expect(attr(open, 'class')).toContain('open')
        await expect(open).toHaveAttribute('aria-labelledby', 'confirm-dialog-title')
        await waitFor(() => expect(within(open).getByText(/no longer see Rifter Fleet/)).toBeVisible())
        await waitFor(() => expect(within(open).getByRole('button', { name: 'Retire doctrine' })).toBeVisible())
        await expect(within(open).getByRole('button', { name: 'Keep doctrine' })).toBeInTheDocument()
        await expect(within(open).queryByRole('button', { name: 'Yes' })).toBeNull()
    },
}

export const Confirm = {
    name: 'Accept resolves true',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const result = show(canvasElement, DOCTRINE)
        const open = await canvas.findByRole('dialog', { name: DOCTRINE.title })
        await userEvent.click(await within(open).findByRole('button', { name: 'Retire doctrine' }))
        await expect(await result).toBe(true)
        await waitFor(() => expect(canvas.queryByRole('dialog')).toBeNull())
    },
}

export const Cancel = {
    name: 'Cancel resolves false',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const result = show(canvasElement, DOCTRINE)
        const open = await canvas.findByRole('dialog', { name: DOCTRINE.title })
        await userEvent.click(await within(open).findByRole('button', { name: 'Keep doctrine' }))
        await expect(await result).toBe(false)
        await waitFor(() => expect(canvas.queryByRole('dialog')).toBeNull())
    },
}

export const BackdropCancels = {
    name: 'Backdrop click cancels',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const result = show(canvasElement, DOCTRINE)
        await canvas.findByRole('dialog', { name: DOCTRINE.title })
        await userEvent.click(canvasElement.querySelector('.confirm-dialog-backdrop') as HTMLElement)
        await expect(await result).toBe(false)
    },
}

export const EscapeCancels = {
    name: 'Escape cancels',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const result = show(canvasElement, DOCTRINE)
        await canvas.findByRole('dialog', { name: DOCTRINE.title })
        await userEvent.keyboard('{Escape}')
        await expect(await result).toBe(false)
    },
}

export const AcceptDisabled = {
    name: 'Accept disabled until ready',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        show(canvasElement, {
            title: 'Send invites to 12 pilots?',
            content: 'Pick at least one ship first.',
            accept_label: 'Send invites',
            cancel_label: 'Cancel',
            accept_disabled: true,
        })
        const open = await canvas.findByRole('dialog', { name: /Send invites/ })
        await waitFor(() => expect(within(open).getByRole('button', { name: 'Send invites' })).toBeDisabled())
        await expect(within(open).getByRole('button', { name: 'Cancel' })).toBeEnabled()
    },
}

export const ButtonColors = {
    name: 'Accept is green, cancel the quiet outline',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        show(canvasElement, DOCTRINE)
        const open = await canvas.findByRole('dialog', { name: DOCTRINE.title })
        const accept = open.querySelector('[data-accept]') as HTMLElement
        const cancel = open.querySelector('[data-cancel]') as HTMLElement
        await waitFor(() => expect(attr(accept, 'style')).toContain('--button_background_color: var(--green)'))
        await expect(cancel).toHaveClass('outline')
        await expect(accept).not.toHaveClass('outline')
    },
}

export const LabelsRequired = {
    name: 'No labels, no dialog',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(show(canvasElement, { title: 'Delete this order?', content: 'It goes.' })).rejects.toThrow(/accept_label/)
        await expect(show(canvasElement, { title: 'Delete this order?', accept_label: 'Delete order' })).rejects.toThrow(/cancel_label/)
        await expect(within(canvasElement).queryByRole('dialog')).toBeNull()
    },
}

export const FromHtmx = {
    name: 'Asked before an htmx request',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        // What confirm_attributes() puts on an hx-* element; htmx fires htmx:confirm before the request.
        const trigger = document.createElement('button')
        trigger.dataset.confirm = JSON.stringify(DOCTRINE)
        trigger.setAttribute('x-on:htmx:confirm', 'confirm_htmx_request($event)')
        canvasElement.querySelector('[data-page-scope]')!.appendChild(trigger)
        await (window as any).Alpine.nextTick()

        const issueRequest = fn()
        const went_ahead = trigger.dispatchEvent(new CustomEvent('htmx:confirm', { bubbles: true, cancelable: true, detail: { elt: trigger, issueRequest } }))
        await expect(went_ahead).toBe(false)
        const open = await within(canvasElement).findByRole('dialog', { name: DOCTRINE.title })
        await userEvent.click(await within(open).findByRole('button', { name: 'Retire doctrine' }))
        await waitFor(() => expect(issueRequest).toHaveBeenCalledWith(true))
        trigger.remove()
    },
}
