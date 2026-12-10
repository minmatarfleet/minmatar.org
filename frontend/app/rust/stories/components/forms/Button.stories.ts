import { expect, within } from 'storybook/test'
import Button from '@components/blocks/Button.astro'
import FlagIcon from '@components/icons/FlagIcon.astro'
import { BUTTON_COLORS, BUTTON_SIZES, BUTTON_VARIANTS, radio_control, select_control } from '../../_controls'

export default {
    title: 'Components/Forms/Button',
    component: Button,
    parameters: {
        docs: {
            description: {
                component: [
                    'Every action on the site. Renders an `<a>` when `href` is set and a `<button>` otherwise.',
                    '**Pick the `variant` by what the action does, not by colour:**',
                    '- `primary`: the one main action of a page or partial (Join fleet, Submit SRP, Save). At most one per file; the `multiple_primary_buttons` conventions rule enforces it. Solid `--fleet-red`.\n- `secondary` (the default): every other action beside it (Edit, Copy link, Filter). A faint fill and a visible edge, so it still reads as a button on a phone.\n- `tertiary`: text-like, for low-weight actions that should not compete (Cancel, Show more, Details). No fill or edge until hovered.\n- `danger`: destroys or removes something (Delete, Remove pilot, Cancel fleet). A red edge and red text on a dark tint: it never shares the primary\'s solid fill, so a destructive button never looks like the main action. Pair it with a confirmation that names the target.',
                    'The legacy props still work: `outline` is `secondary`, `color="transparent"` is `tertiary`, and any other explicit `color` keeps its solid fill. Prefer `variant` in new code; when both are set, `variant` wins. All four variants use tokens only, so colour-blind mode (which swaps `--fleet-red`) carries through.',
                    'A `<button>` is rendered `disabled` and Alpine enables it on load (`x-init`), so it cannot be clicked before the page is interactive; pass `off_disable` to skip that, or `disabled` to keep it unavailable.',
                    '`external` links open a "leaving the website" dialog first. Reuse this component instead of styling a raw `<button>` (docs/frontend-design.md §4).',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        variant: radio_control(BUTTON_VARIANTS, 'Emphasis. `primary` once per page or partial, `secondary` by default, `tertiary` text-like, `danger` for destructive actions.'),
        color: select_control(BUTTON_COLORS, 'Legacy solid fill. `transparent` is the tertiary variant; ignored when `variant` is set.'),
        size: radio_control(BUTTON_SIZES, '`sm` for dense rows and tables, `lg` everywhere else.'),
        href: { control: 'text', description: 'Renders an anchor instead of a button.' },
        narrow: { control: 'boolean', description: 'Less inline padding.' },
        outline: { control: 'boolean', description: 'Legacy alias for `variant="secondary"`.' },
        centered: { control: 'boolean', description: 'Center the label and icon.' },
        disabled: { control: 'boolean', description: 'Unavailable: dimmed, `aria-disabled`, never enabled by Alpine.' },
        off_disable: { control: 'boolean', description: 'Render enabled from the server (no Alpine gate).' },
        new_tab: { control: 'boolean' },
        external: { control: 'boolean', description: 'Ask before leaving the site.' },
    },
    args: {
        size: 'lg',
        narrow: false,
        outline: false,
        centered: true,
        disabled: false,
        off_disable: false,
        slots: { default: 'Join fleet' },
    },
}

export const Default = {
    name: 'Default (secondary)',
    args: { slots: { default: 'Copy link' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const button = canvas.getByRole('button', { name: 'Copy link' })
        await expect(button).toHaveClass('button')
        await expect(button).toHaveAttribute('data-size', 'lg')
        // No variant and no colour: the quieter secondary button, with no inline fill.
        await expect(button).toHaveAttribute('data-variant', 'secondary')
        await expect(button).not.toHaveAttribute('style')
        // Alpine removes the load-time `disabled` once the page is interactive.
        await expect(button).toBeEnabled()
    },
}

export const Primary = {
    args: { variant: 'primary', slots: { default: 'Join fleet' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button', { name: 'Join fleet' })
        await expect(button).toHaveAttribute('data-variant', 'primary')
        await expect(button).not.toHaveAttribute('style')
    },
}

export const Secondary = {
    args: { variant: 'secondary', slots: { default: 'Edit' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Edit' })).toHaveAttribute('data-variant', 'secondary')
    },
}

export const Tertiary = {
    args: { variant: 'tertiary', slots: { default: 'Show more' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Show more' })).toHaveAttribute('data-variant', 'tertiary')
    },
}

export const Danger = {
    args: { variant: 'danger', slots: { default: 'Cancel fleet' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button', { name: 'Cancel fleet' })
        await expect(button).toHaveAttribute('data-variant', 'danger')
        await expect(button).not.toHaveAttribute('style')
    },
}

export const DangerLooksApart = {
    name: 'Danger never shares the primary fill',
    tags: ['browser'], // compares computed styles from the component's CSS
    args: { variant: 'danger', slots: { default: 'Delete order' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const danger = within(canvasElement).getByRole('button', { name: 'Delete order' })
        const danger_fill = getComputedStyle(danger).backgroundColor
        const danger_text = getComputedStyle(danger).color
        // Same element, switched to primary: the fill and the text colour both change.
        danger.setAttribute('data-variant', 'primary')
        await expect(getComputedStyle(danger).backgroundColor).not.toBe(danger_fill)
        await expect(getComputedStyle(danger).color).not.toBe(danger_text)
        danger.setAttribute('data-variant', 'danger')
    },
}

export const VariantWinsOverColor = {
    name: 'Variant wins over color',
    args: { variant: 'danger', color: 'green', slots: { default: 'Remove pilot' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button', { name: 'Remove pilot' })
        await expect(button).toHaveAttribute('data-variant', 'danger')
        await expect(button).not.toHaveAttribute('style')
    },
}

export const LegacyColor = {
    name: 'Legacy color keeps its fill',
    args: { color: 'alliance-blue', slots: { default: 'Alliance blue' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button')
        await expect(button).not.toHaveAttribute('data-variant')
        await expect(button.getAttribute('style')).toContain('var(--alliance-blue)')
        await expect(button.getAttribute('style')).toContain('var(--button-color)')
    },
}

export const Transparent = {
    name: 'Legacy transparent (tertiary)',
    args: { color: 'transparent', slots: { default: 'Cancel' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button', { name: 'Cancel' })
        await expect(button).toHaveAttribute('data-variant', 'tertiary')
    },
}

export const Small = {
    args: { size: 'sm', slots: { default: 'Edit' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('button')).toHaveAttribute('data-size', 'sm')
    },
}

export const Narrow = {
    args: { narrow: true, slots: { default: 'Narrow' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('button')).toHaveClass('narrow')
    },
}

export const WithIcon = {
    args: {
        slots: {
            icon: { component: FlagIcon },
            default: 'Report',
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button', { name: /Report/ })
        await expect(button.querySelector('svg')).not.toBeNull()
    },
}

export const Link = {
    args: { href: '/fleets/', slots: { default: 'Upcoming fleets' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const link = within(canvasElement).getByRole('link', { name: 'Upcoming fleets' })
        await expect(link).toHaveAttribute('href', '/fleets/')
        await expect(link).not.toHaveAttribute('target')
        await expect(link).not.toHaveAttribute('disabled')
    },
}

export const NewTab = {
    args: { href: '/doctrines/', new_tab: true, slots: { default: 'Doctrines' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const link = within(canvasElement).getByRole('link')
        await expect(link).toHaveAttribute('target', '_blank')
        await expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    },
}

export const External = {
    args: { href: 'https://zkillboard.com/alliance/99011978/', external: true, slots: { default: 'zKillboard' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const link = within(canvasElement).getByRole('link', { name: 'zKillboard' })
        await expect(link).toHaveAttribute('target', '_blank')
        await expect(link).toHaveAttribute('rel', 'nofollow noopener noreferrer')
        await expect(link.getAttribute('x-data')).toContain('show_external_link_disclaimer')
    },
}

export const Disabled = {
    args: { disabled: true, slots: { default: 'Fleet full' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button', { name: 'Fleet full' })
        await expect(button).toBeDisabled()
        await expect(button).toHaveAttribute('aria-disabled', 'true')
        await expect(button).toHaveClass('is-disabled')
    },
}

export const EnabledWithoutAlpine = {
    name: 'Enabled without Alpine (off_disable)',
    args: { off_disable: true, slots: { default: 'Submit' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button')
        await expect(button).toBeEnabled()
        await expect(button).not.toHaveAttribute('x-init')
    },
}

export const FocusRing = {
    name: 'Keyboard focus ring',
    tags: ['browser'], // asserts the computed style from the component's CSS
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const field = canvasElement.querySelector(".button") as HTMLElement
        await expect(getComputedStyle(field).outlineStyle).toBe('none')
        field.focus()
        // Same double highlight outline as links (`a:focus-visible` in _global.scss).
        await expect(getComputedStyle(field).outlineStyle).toBe('double')
        await expect(getComputedStyle(field).outlineColor).not.toBe('rgba(0, 0, 0, 0)')
    },
}

export const Outline = {
    name: 'Legacy outline (secondary)',
    args: { outline: true, color: 'green', slots: { default: 'Join our Discord' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button', { name: 'Join our Discord' })
        await expect(button).toHaveAttribute('data-variant', 'secondary')
        await expect(button).not.toHaveAttribute('style')
    },
}

export const DisabledDanger = {
    name: 'Disabled danger',
    args: { variant: 'danger', disabled: true, slots: { default: 'Delete order' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button', { name: 'Delete order' })
        await expect(button).toHaveAttribute('data-variant', 'danger')
        await expect(button).toBeDisabled()
        await expect(button).toHaveAttribute('aria-disabled', 'true')
    },
}

export const PrimaryLink = {
    name: 'Primary link',
    args: { variant: 'primary', href: '/fleets/', slots: { default: 'Upcoming fleets' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const link = within(canvasElement).getByRole('link', { name: 'Upcoming fleets' })
        await expect(link).toHaveAttribute('data-variant', 'primary')
    },
}
