import { expect, screen, userEvent, waitFor, within } from 'storybook/test'
import DialogButton from '@components/blocks/DialogButton.astro'
import Input from '@components/blocks/Input.astro'
import Button from '@components/blocks/Button.astro'
import DialogActions from '@components/blocks/DialogActions.astro'
import { BUTTON_COLORS, BUTTON_SIZES, radio_control, select_control } from '../../_controls'

// happy-dom (the vitest DOM) returns the server-rendered value from `getAttribute`/`classList` for attributes
// Alpine rebinds; the live attribute list is right there and in the browser.
const attr = (el: Element, name: string) => Array.from(el.attributes).find((a) => a.name === name)?.value

const FLEET_FORM = [
    { component: Input, props: { name: 'name', value: 'Rifter Fleet Friday', 'aria-label': 'Fleet name' } },
    { component: Input, props: { name: 'doctrine', value: 'Fleet Rifter (Armor)', 'aria-label': 'Doctrine' } },
]

export default {
    title: 'Components/Overlays/DialogButton',
    component: DialogButton,
    parameters: {
        docs: {
            description: {
                component: [
                    'A button that opens its own dialog. The trigger is the default slot (a `Button`, or a bare `StylessButton` with `styless`), the dialog content is the `dialog` slot, with optional `header` and `footer` slots. The dialog is teleported to `<body>` (`x-teleport`), traps focus while open and is `inert` and `aria-hidden` when closed.',
                    'Use it when the trigger and its content belong together (an edit form, a details panel). For one shared prompt opened from anywhere use `AlertDialog`, `ConfirmDialog` or `Modal`. Load heavy content lazily with `LazyPartial` or `hx-trigger="intersect once"` inside the `dialog` slot; teleported content is processed by htmx when the dialog is created.',
                    'Pick a `width`; the box, the title row and the colours are the same everywhere (see `Dialog`). End a form with `DialogActions`. Escape, a click outside and the X close it. `disable_when_open` disables the trigger while the dialog is open (listens to `dialog_opened`/`dialog_closed`). Inside a Swiper pass `inside_swiper` so touch-drag is paused while open. If the `dialog` slot is missing a debug message is shown instead.',
                    'Start the content with one heading, which becomes the title beside the X, or pass `dialog_title`. On a phone the dialog is a drawer from the bottom edge. The `bar` slot puts an action beside the X there (Clear, Reset), and content with the class `dialog-foot` stays at the bottom edge while the rest scrolls. Neither changes the desktop dialog: the `bar` slot is hidden, so give desktop its own button.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        size: radio_control(BUTTON_SIZES, 'Trigger button size.'),
        color: select_control(BUTTON_COLORS, 'Trigger button color.'),
        hidden: { control: 'boolean', description: 'Hide the trigger visually (the dialog is opened from elsewhere via its Alpine scope).' },
        narrow: { control: 'boolean', description: 'Less inline padding on the trigger.' },
        id: { control: 'text', description: 'Id for the trigger button.' },
        width: { control: 'radio', options: ['small', 'medium', 'large'], description: 'Desktop width: 512, 704 or 960px.' },
        inside_swiper: { control: 'boolean', description: 'Pause Swiper touch-drag while the dialog is open.' },
        disable_when_open: { control: 'boolean', description: 'Disable the trigger while the dialog is open.' },
        styless: { control: 'boolean', description: 'Render the trigger as an unstyled button instead of a `Button`.' },
        dialog_title: { control: 'text', description: 'The title beside the X, for content without a heading.' },
    },
    args: {
        size: 'lg',
        color: 'green',
        hidden: false,
        narrow: false,
        width: 'medium',
        inside_swiper: false,
        disable_when_open: false,
        styless: false,
        slots: {
            default: 'Edit fleet',
            header: '<h3>Edit fleet</h3>',
            dialog: FLEET_FORM,
        },
    },
}

const dialog = () => screen.getByRole('dialog', { hidden: true })

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const trigger = within(canvasElement).getByRole('button', { name: 'Edit fleet' })
        // Closed: teleported to the body, inert and hidden from assistive tech.
        await expect(canvasElement.contains(dialog())).toBe(false)
        await expect(dialog()).toHaveAttribute('aria-hidden', 'true')

        await userEvent.click(trigger)
        const open = await screen.findByRole('dialog')
        await expect(attr(open, 'class')).toContain('open')
        await waitFor(() => expect(within(open).getByRole('heading', { name: 'Edit fleet' })).toBeVisible())
        await expect(within(open).getByRole('textbox', { name: 'Fleet name' })).toHaveValue('Rifter Fleet Friday')
        await expect(open).toHaveAttribute('data-width', 'medium')
    },
}

export const CloseButton = {
    name: 'Corner button closes',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Edit fleet' }))
        const open = await screen.findByRole('dialog')
        await userEvent.click(open.querySelector('.dialog-close') as HTMLElement)
        await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
        await expect(dialog()).toHaveAttribute('aria-hidden', 'true')
    },
}

export const EscapeCloses = {
    name: 'Escape closes',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Edit fleet' }))
        await screen.findByRole('dialog')
        await userEvent.keyboard('{Escape}')
        await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    },
}

export const HeaderAndFooter = {
    args: {
        color: 'alliance-blue',
        slots: {
            default: 'Join fleet',
            header: '<h3>Join Stratop Fleet</h3>',
            dialog: '<p>Undock at 19:00 EVE. Fit: Stabber, Fleet Stabber (Shield). Join the fleet voice channel before undocking.</p>',
            footer: { component: DialogActions, slots: { default: { component: Button, props: { size: 'sm', type: 'submit' }, slots: { default: 'Join fleet' } } } },
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const trigger = within(canvasElement).getByRole('button', { name: 'Join fleet' })
        await expect(trigger.getAttribute('style')).toContain('var(--alliance-blue)')
        await userEvent.click(trigger)
        const open = await screen.findByRole('dialog')
        await waitFor(() => expect(within(open).getByRole('heading', { name: 'Join Stratop Fleet' })).toBeVisible())
        await waitFor(() => expect(within(open).getByText(/Undock at 19:00/)).toBeVisible())
        await waitFor(() => expect(within(open).getByRole('button', { name: 'Join fleet' })).toBeVisible())
    },
}

export const SmallDialog = {
    args: {
        width: 'small',
        slots: { default: 'Pilot card', dialog: '<h3>Pilot card</h3><p>Kel&#8217;dar Atram, Rattini Tribe (A-RAT).</p>' },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Pilot card' }))
        const open = await screen.findByRole('dialog')
        await waitFor(() => expect(within(open).getByText(/Rattini Tribe/)).toBeVisible())
        await expect(open).toHaveAttribute('data-width', 'small')
    },
}

export const DisableWhenOpen = {
    args: { disable_when_open: true },
    // `dialog_opened`/`dialog_closed` are dispatched by dialog content; click-through only checks the wiring.
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const root = canvasElement.querySelector('[x-data]') as HTMLElement
        await expect(root.getAttribute('@dialog_opened.stop') ?? root.getAttribute('x-on:dialog_opened.stop')).toContain('setAttribute')
        await expect(root.getAttribute('@dialog_closed.stop') ?? root.getAttribute('x-on:dialog_closed.stop')).toContain('removeAttribute')
    },
}

export const Styless = {
    args: { styless: true, slots: { default: 'Fleet details', dialog: '<p>FC Sneak, 24 pilots, undock 19:00 EVE.</p>' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const trigger = within(canvasElement).getByRole('button', { name: 'Fleet details' })
        // No Button chrome: the trigger is a bare button.
        await expect(trigger).not.toHaveClass('button')
        await userEvent.click(trigger)
        await waitFor(() => expect(screen.getByText(/24 pilots/)).toBeVisible())
    },
}

export const SmallNarrowTrigger = {
    args: { size: 'sm', narrow: true, color: 'transparent', slots: { default: 'Details', dialog: '<p>Order #4412: 50x Rifter, contract to Amamake.</p>' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const trigger = within(canvasElement).getByRole('button', { name: 'Details' })
        await expect(trigger).toHaveAttribute('data-size', 'sm')
        await expect(trigger).toHaveClass('narrow')
        // `transparent` reads as the text-like tertiary Button.
        await expect(trigger).toHaveAttribute('data-variant', 'tertiary')
    },
}

export const PhoneBarAndFoot = {
    name: 'Phone: an action in the bar and a fixed foot',
    args: {
        size: 'sm',
        slots: {
            default: 'Filters',
            bar: '<button type="button" class="styless-button">Clear</button>',
            dialog: '<h2>Filters</h2><p>Running low, Sold out, Overpriced.</p><div class="dialog-foot"><button type="button" class="button" data-variant="primary" x-on:click="close_dialog()">Show 15 items</button></div>',
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Filters' }))
        const open = await screen.findByRole('dialog')
        await waitFor(() => expect(open.contains(document.activeElement)).toBe(true))
        await expect(open.querySelector('.dialog-bar .dialog-bar__action')?.textContent).toContain('Clear')
        await userEvent.click(await within(open).findByRole('button', { name: 'Show 15 items' }))
        await waitFor(() => expect(attr(open, 'class')).not.toMatch(/\bopen\b/))
    },
}

export const MissingDialogSlot = {
    name: 'Missing dialog slot shows a debug message',
    args: { slots: { default: 'Broken dialog' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Broken dialog' }))
        const open = await screen.findByRole('dialog')
        // The placeholder is rendered so a forgotten slot is obvious during development.
        await expect(open.querySelector('.cover-body')?.textContent?.trim().length).toBeGreaterThan(0)
    },
}

export const LazyContent = {
    name: 'Content loaded with htmx on open',
    tags: ['browser'],
    args: {
        slots: {
            default: 'Fleet roster',
            header: '<h3>Fleet roster</h3>',
            dialog: '<div hx-get="/partials/fleet_roster_component" hx-trigger="intersect once" hx-swap="innerHTML"><p>Loading...</p></div>',
        },
    },
    parameters: {
        htmx: { '/partials/fleet_roster_component': { body: '<ul><li>Kel&#8217;dar Atram (FC)</li><li>Sneak (Scout)</li></ul>', delay: 300 } },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Fleet roster' }))
        const open = await screen.findByRole('dialog')
        await waitFor(() => expect(within(open).getByText(/Sneak \(Scout\)/)).toBeVisible(), { timeout: 4000 })
        await expect((window as any).__rust_htmx_requests.length).toBeGreaterThan(0)
    },
}
