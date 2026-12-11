import { expect, fn, userEvent, waitFor, within } from 'storybook/test'
import DestructiveConfirm from '@components/blocks/DestructiveConfirm.astro'
import PageScope from '../../../components/PageScope.astro'
import WithConfirmDialog from '../../../components/WithConfirmDialog.astro'
import { BUTTON_COLORS, BUTTON_SIZES, radio_control, select_control } from '../../_controls'

// happy-dom (the vitest DOM) returns the server-rendered value from `getAttribute` for attributes Alpine
// rebinds; the live attribute list is right there and in the browser.
const attr = (el: Element, name: string) => Array.from(el.attributes).find((a) => a.name === name)?.value

const scope = (canvasElement: HTMLElement) => (window as any).Alpine.$data(canvasElement.querySelector('[data-page-scope]'))

/**
 * What htmx does before the trigger's request: it fires `htmx:confirm` and sends the
 * request only if nothing cancels it, or when the handler calls `issueRequest(true)`.
 * Returns the spy for `issueRequest` and whether htmx would have gone ahead on its own.
 */
function request(trigger: HTMLElement) {
    const issueRequest = fn()
    const event = new CustomEvent('htmx:confirm', { bubbles: true, cancelable: true, detail: { elt: trigger, issueRequest } })
    const went_ahead = trigger.dispatchEvent(event)
    return { issueRequest, went_ahead }
}

const open_dialog = async (canvasElement: HTMLElement, name: RegExp | string) =>
    within(canvasElement).findByRole('dialog', { name })

const ORDER = {
    action_label: 'Delete order',
    target: 'Order #1234: 3 Rifter, 1 Scythe',
    consequence: 'The builders who claimed it lose the claim, and the order leaves the market list.',
    'hx-post': '/partials/orders_component/?delete=1234',
    'hx-target': '#orders',
}

export default {
    title: 'Components/Overlays/DestructiveConfirm',
    component: DestructiveConfirm,
    decorators: [WithConfirmDialog, PageScope],
    parameters: {
        docs: {
            description: {
                component: [
                    'A button for an action that removes, ends or cannot be undone. Its htmx request waits for the site\'s `ConfirmDialog`, which names the action, the target and the consequence before anything happens. It replaces the browser\'s `hx-confirm`, which only says OK/Cancel.',
                    'Required: `action_label` (a verb phrase: "Delete order", "Remove pilot", which is also the dialog title and the accept button), `target` (what it acts on, by name) and `consequence` (what happens). Rendering it without one throws. Optional: `amount` ("42.5M ISK"), `affected_count`, `losses` (what goes with it, one line each) and `type_to_confirm`: the accept button stays disabled until the pilot types that text (case and outer spaces ignored), and the typed text is sent as `confirm_text` so the server can check it too.',
                    'Pass the request as on any `Button` (`hx-post`, `hx-target`, `hx-swap`, `hx-vals`). On a form or another element, spread `destructive_confirm_attributes({ ... })` from `@helpers/confirm_dialog`; for a non-destructive question use `confirm_attributes({ title, content, accept_label, cancel_label })`. From Alpine, call `show_destructive_confirm({ action_label, target, consequence, hx })` on the page scope.',
                    'The accept button is the red danger fill and the cancel button the quiet outline, so the two never look alike. On a phone the buttons stack full width, accept on top, and the corner close button stays reachable. The page layout renders the dialog; the stories add it with the `WithConfirmDialog` and `PageScope` decorators.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        action_label: { control: 'text', description: 'Required. A verb phrase: the trigger, the dialog title and the accept button.' },
        target: { control: 'text', description: 'Required. What the action acts on, by name.' },
        consequence: { control: 'text', description: 'Required. What happens when it goes ahead.' },
        amount: { control: 'text', description: 'An amount at stake, pre-formatted.' },
        affected_count: { control: 'number', description: 'How many things or people it touches.' },
        losses: { control: 'object', description: 'What goes with it, one line each.' },
        type_to_confirm: { control: 'text', description: 'Accept stays disabled until this is typed; sent as `confirm_text`.' },
        cancel_label: { control: 'text', description: 'The cancel button; "Cancel" by default.' },
        size: radio_control(BUTTON_SIZES, 'Trigger size.'),
        color: select_control(BUTTON_COLORS, 'Trigger colour.'),
        narrow: { control: 'boolean', description: 'Less inline padding on the trigger.' },
        outline: { control: 'boolean', description: 'The quiet outline trigger (for a row action next to others).' },
    },
    args: {
        ...ORDER,
        size: 'sm',
        color: 'fleet-red',
        narrow: false,
        outline: false,
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const trigger = within(canvasElement).getByRole('button', { name: 'Delete order' })
        await expect(trigger).toHaveAttribute('hx-post', ORDER['hx-post'])

        const { issueRequest, went_ahead } = request(trigger)
        // The request is held until the pilot answers.
        await expect(went_ahead).toBe(false)
        const open = await open_dialog(canvasElement, 'Delete order')
        await waitFor(() => expect(within(open).getByText(ORDER.target)).toBeVisible())
        await expect(within(open).getByText(/lose the claim/)).toBeVisible()

        const accept = within(open).getByRole('button', { name: 'Delete order' })
        await expect(within(open).getByRole('button', { name: 'Cancel' })).toBeInTheDocument()
        await userEvent.click(accept)
        await waitFor(() => expect(issueRequest).toHaveBeenCalledWith(true))
    },
}

export const CancelKeepsIt = {
    name: 'Cancel sends nothing',
    args: { cancel_label: 'Keep order' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const trigger = within(canvasElement).getByRole('button', { name: 'Delete order' })
        const { issueRequest } = request(trigger)
        const open = await open_dialog(canvasElement, 'Delete order')
        await userEvent.click(await within(open).findByRole('button', { name: 'Keep order' }))
        await waitFor(() => expect(within(canvasElement).queryByRole('dialog')).toBeNull())
        await expect(issueRequest).not.toHaveBeenCalled()
    },
}

export const AcceptLooksDestructive = {
    name: 'Accept is the danger fill, cancel the quiet outline',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        request(within(canvasElement).getByRole('button', { name: 'Delete order' }))
        const open = await open_dialog(canvasElement, 'Delete order')
        const accept = open.querySelector('[data-accept]') as HTMLElement
        const cancel = open.querySelector('[data-cancel]') as HTMLElement
        await waitFor(() => expect(attr(accept, 'style')).toContain('--button_background_color: var(--fleet-red)'))
        await expect(attr(accept, 'data-danger')).toBe('true')
        await expect(cancel).toHaveClass('outline')
        await expect(accept).not.toHaveClass('outline')
    },
}

export const AmountAndCount = {
    name: 'Amount and affected count',
    args: {
        action_label: 'Reject SRP',
        target: 'Kel\'dar Atram: Scythe Fleet Issue',
        consequence: 'The pilot is told the loss is not covered and the request closes.',
        amount: '42.5M ISK',
        affected_count: 3,
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        request(within(canvasElement).getByRole('button', { name: 'Reject SRP' }))
        const open = await open_dialog(canvasElement, 'Reject SRP')
        await waitFor(() => expect(within(open).getByText('42.5M ISK')).toBeVisible())
        await waitFor(() => expect(within(open).getByText('3 affected')).toBeVisible())
    },
}

export const TypeToConfirm = {
    name: 'Type to confirm',
    args: {
        action_label: 'Delete account',
        target: 'Your account (main: Kel\'dar Atram)',
        consequence: 'You are signed out and the account is deleted at once. It cannot be undone.',
        losses: ['Your link to 4 pilots, and their ESI tokens here', 'Your Discord link and its roles from the site'],
        type_to_confirm: 'Kel\'dar Atram',
        'hx-post': '/partials/account_deletion_component/?action=delete',
        'hx-target': undefined,
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const trigger = within(canvasElement).getByRole('button', { name: 'Delete account' })
        const { issueRequest } = request(trigger)
        const open = await open_dialog(canvasElement, 'Delete account')
        await waitFor(() => expect(within(open).getByText(/Discord link and its roles/)).toBeVisible())
        const accept = within(open).getByRole('button', { name: 'Delete account' })
        await waitFor(() => expect(accept).toBeDisabled())

        const field = await within(open).findByRole('textbox', { name: /Type Kel'dar Atram to confirm/ })
        await userEvent.type(field, 'Keldar')
        await expect(accept).toBeDisabled()
        await userEvent.clear(field)
        await userEvent.type(field, '  kel\'dar atram ')
        await waitFor(() => expect(accept).toBeEnabled())

        await userEvent.click(accept)
        await waitFor(() => expect(issueRequest).toHaveBeenCalledWith(true))
        // The typed name goes with the request, so the server checks it too.
        await expect(JSON.parse(trigger.getAttribute('hx-vals') ?? '{}')).toEqual({ confirm_text: 'kel\'dar atram' })
    },
}

export const MissingPropRejects = {
    name: 'A missing required prop is refused',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        // The component throws at render (testing/components/blocks/DestructiveConfirm.test.ts);
        // from Alpine the promise rejects and no dialog opens.
        await expect(scope(canvasElement).show_destructive_confirm({ action_label: 'Delete order', target: 'Order #1234' }))
            .rejects.toThrow(/consequence/)
        await expect(scope(canvasElement).show_confirm_dialog({ title: 'Remove pilot?', content: 'Sneak leaves the fleet.' }))
            .rejects.toThrow(/accept_label, cancel_label/)
        await expect(within(canvasElement).queryByRole('dialog')).toBeNull()
    },
}

export const OnAPhone = {
    name: 'On a phone (390px)',
    parameters: { viewport: { defaultViewport: 'mobile1' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        request(within(canvasElement).getByRole('button', { name: 'Delete order' }))
        const open = await open_dialog(canvasElement, 'Delete order')
        // The corner close button is there, named and reachable.
        const close = within(open).getByRole('button', { name: 'Close' })
        await expect(close).toBeInTheDocument()
        const actions = open.querySelector('.dialog-base-actions') as HTMLElement
        await expect(actions).not.toBeNull()
        if (window.innerWidth <= 768) {
            // Stacked full width, nothing clipped: each button is as wide as the row and inside the viewport.
            await waitFor(() => expect(getComputedStyle(actions).flexDirection).toBe('column-reverse'))
            for (const button of Array.from(actions.querySelectorAll('.button')) as HTMLElement[]) {
                const box = button.getBoundingClientRect()
                await expect(Math.round(box.width)).toBe(Math.round(actions.getBoundingClientRect().width))
                await expect(box.right).toBeLessThanOrEqual(window.innerWidth)
            }
        }
        await userEvent.click(close)
        await waitFor(() => expect(within(canvasElement).queryByRole('dialog')).toBeNull())
    },
}
