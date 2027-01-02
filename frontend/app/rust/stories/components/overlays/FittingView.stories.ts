import { expect, waitFor } from 'storybook/test'
import FittingView from '@components/blocks/FittingView.astro'

type Ctx = { canvasElement: HTMLElement }

// happy-dom (the vitest DOM) returns the server-rendered value for attributes Alpine rebinds; read the live list.
const attr = (el: Element, name: string) => Array.from(el.attributes).find((a) => a.name === name)?.value

const dialog = (canvasElement: HTMLElement) => canvasElement.querySelector('dialog.fitting-view') as HTMLDialogElement

// What a FittingViewLink sends on a plain click.
const open = (title: string, subtitle: string) =>
    window.dispatchEvent(new CustomEvent('fitting-view-open', { detail: { title, subtitle } }))

export default {
    title: 'Components/Overlays/FittingView',
    component: FittingView,
    parameters: {
        docs: {
            description: {
                component: [
                    'Shows a fitting, or its skill plan, without leaving the page. Put one `FittingView` on a page and open it with a `FittingViewLink` (a Fleet Roles ship card\'s "View fitting" and "View skill plan"): a plain click opens the dialog and htmx loads `/partials/fitting_view_component` into it; a ctrl/cmd/middle click still opens the fitting page.',
                    'The body is a `FittingDetails`: the ring, and beside it the Overview, Skill plan, Purchase and History tabs. It is one height for every tab; on a desktop only the open tab scrolls. The partial fills the header\'s Copy, Share and full page icon out of band; closing empties them.',
                    'Built like the `ContentViewer`: a native `<dialog>` (top layer, focus trap, Escape) that is a tall drawer from the bottom edge at 60rem and below, with the title, Share, the full page icon and the X on top. Opening adds a `#fitting` history entry, so Back closes it instead of leaving the page; closing empties the body.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        class: { control: 'text', description: 'Extra classes on the dialog.' },
    },
    args: {},
}

export const Default = {
    name: 'Closed until a link opens it',
    play: async ({ canvasElement }: Ctx) => {
        const view = dialog(canvasElement)
        await expect(view).not.toBeNull()
        await expect(view.hasAttribute('open')).toBe(false)
        await expect(view).toHaveAttribute('aria-labelledby', 'fitting-view-title')
        await expect(canvasElement.querySelector('#fitting-view-body')).not.toBeNull()
    },
}

export const Opens = {
    name: 'Opens with the fit and the role line',
    play: async ({ canvasElement }: Ctx) => {
        const view = dialog(canvasElement)
        open('[FL33T] Disruptive Exequror Navy Issue', 'Fleet Disruption · Anchor tackle')
        await waitFor(() => expect(view.hasAttribute('open')).toBe(true))
        await waitFor(() => expect(view.querySelector('#fitting-view-title')?.textContent).toBe('[FL33T] Disruptive Exequror Navy Issue'))
        await expect(view.querySelector('.fitting-view__heading p')?.textContent).toBe('Fleet Disruption · Anchor tackle')
        // Loading until the partial lands.
        await expect(attr(view, 'data-loading')).toBe('true')
    },
}

export const CloseButton = {
    name: 'Close button empties and closes it',
    play: async ({ canvasElement }: Ctx) => {
        const view = dialog(canvasElement)
        open('[0X] Bifrost', 'Fleet Disruption · Booshing')
        await waitFor(() => expect(view.hasAttribute('open')).toBe(true))
        const body = view.querySelector('#fitting-view-body') as HTMLElement
        const actions = view.querySelector('#fitting-view-actions') as HTMLElement
        actions.innerHTML = '<button type="button">Copy</button>'
        body.innerHTML = '<div class="fitting-view-content" data-view="skills"><p>Plan</p></div>'
        const alpine = (window as any).Alpine.$data(view)
        await expect(alpine.is_open).toBe(true)
        ;(view.querySelector('.fitting-view__close') as HTMLElement).click()
        await waitFor(() => expect(alpine.is_open).toBe(false))
        await expect(body.innerHTML).toBe('')
        await expect(actions.innerHTML).toBe('')
        // happy-dom's <dialog> keeps `open` after close(); the browser run checks the element itself.
        if (!navigator.userAgent.includes('HappyDOM')) await waitFor(() => expect(view.open).toBe(false))
    },
}

export const LoadsThePlan = {
    name: 'Loads a fit through htmx',
    // htmx swaps the mocked partial in; that needs the browser.
    tags: ['browser'],
    parameters: {
        htmx: {
            '/partials/fitting_view_component': {
                body: '<div class="fitting-view-content" data-view="skills"><p>2,246,400 SP</p></div>',
                delay: 200,
            },
        },
    },
    play: async ({ canvasElement }: Ctx) => {
        const view = dialog(canvasElement)
        const link = document.createElement('a')
        link.href = '/ships/fittings/normal/9001-fl33t-disruptive-exequror-navy-issue/'
        link.setAttribute('hx-get', '/partials/fitting_view_component/?fitting_id=9001&view=skills')
        link.setAttribute('hx-target', '#fitting-view-body')
        link.textContent = 'View skill plan'
        link.addEventListener('click', (event) => { event.preventDefault(); open('[FL33T] Disruptive Exequror Navy Issue', '') })
        canvasElement.append(link)
        ;(window as any).htmx.process(link)
        link.click()
        await waitFor(() => expect(view.querySelector('[data-view="skills"]')).not.toBeNull(), { timeout: 4000 })
        await expect((window as any).Alpine.$data(view).loading).toBe(false)
    },
}
