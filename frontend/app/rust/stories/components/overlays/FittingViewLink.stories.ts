import { expect } from 'storybook/test'
import FittingViewLink from '@components/blocks/FittingViewLink.astro'

type Ctx = { canvasElement: HTMLElement }

const link = (canvasElement: HTMLElement) => canvasElement.querySelector('a.fitting-view-link') as HTMLAnchorElement

// Records fitting-view-open events (what the page's FittingView listens for).
function listen() {
    const seen: any[] = []
    const on = (event: Event) => seen.push((event as CustomEvent).detail)
    window.addEventListener('fitting-view-open', on)
    return { seen, stop: () => window.removeEventListener('fitting-view-open', on) }
}

const click = (el: HTMLElement, init: MouseEventInit = {}) => {
    const event = new MouseEvent('click', { bubbles: true, cancelable: true, button: 0, ...init })
    el.dispatchEvent(event)
    return event
}

export default {
    title: 'Components/Overlays/FittingViewLink',
    component: FittingViewLink,
    parameters: {
        docs: {
            description: {
                component: [
                    'A button that opens a fitting, or its skill plan, in the page\'s `FittingView`. It is a real link to the fitting page, so a new tab, a ctrl/cmd/middle click or no JavaScript still lands there; a plain click opens the view and loads the fit with htmx.',
                    '`view` picks the tab it opens on: `fitting` (the slots) or `skills` (the Minimum / Optimal skill plans). `subtitle` is the line under the fit\'s name in the view, e.g. the Fleet Roles guide and the hull\'s job. It is a `Button`, so `color`, `size` and `outline` style it.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        fitting_id: { control: 'number', description: 'The fitting to show.' },
        fitting_name: { control: 'text', description: 'Its name: the view\'s title and the fitting page\'s slug.' },
        view: { control: 'inline-radio', options: ['fitting', 'skills'], description: 'The tab it opens on.' },
        subtitle: { control: 'text', description: 'The line under the title in the view.' },
        color: { control: 'select', options: ['fleet-red', 'alliance-blue', 'militia-purple', 'green', 'transparent'], description: 'Button colour.' },
        outline: { control: 'boolean', description: 'An outlined (secondary) button.' },
    },
    args: {
        fitting_id: 9001,
        fitting_name: '[FL33T] Disruptive Exequror Navy Issue',
        view: 'fitting',
        subtitle: 'Fleet Disruption · Anchor tackle',
        slots: { default: 'View fitting' },
    },
}

export const Fitting = {
    name: 'View fitting',
    play: async ({ canvasElement }: Ctx) => {
        const a = link(canvasElement)
        await expect(a.getAttribute('href')).toBe('/ships/fittings/normal/9001-fl33t-disruptive-exequror-navy-issue/')
        await expect(a.getAttribute('hx-get')).toContain('/partials/fitting_view_component/?fitting_id=9001&view=fitting')
        await expect(a).toHaveAttribute('hx-target', '#fitting-view-body')
        await expect(a.getAttribute('hx-trigger')).toBe('fitting-view-load')
    },
}

export const SkillPlan = {
    name: 'View skill plan',
    args: { view: 'skills', color: 'transparent', outline: true, slots: { default: 'View skill plan' } },
    play: async ({ canvasElement }: Ctx) => {
        const a = link(canvasElement)
        await expect(a.getAttribute('hx-get')).toContain('view=skills')
        await expect(a).toHaveAttribute('data-view', 'skills')
        await expect(a.classList.contains('outline')).toBe(true)
    },
}

export const PlainClickOpens = {
    name: 'A plain click opens the view; a ctrl-click is a link',
    play: async ({ canvasElement }: Ctx) => {
        const a = link(canvasElement)
        const events = listen()
        try {
            const plain = click(a)
            await expect(plain.defaultPrevented).toBe(true)
            await expect(events.seen.at(-1)).toMatchObject({ title: '[FL33T] Disruptive Exequror Navy Issue', subtitle: 'Fleet Disruption · Anchor tackle' })
            const count = events.seen.length
            const modified = click(a, { ctrlKey: true })
            await expect(modified.defaultPrevented).toBe(false)
            await expect(events.seen.length).toBe(count)
        } finally {
            events.stop()
        }
    },
}
