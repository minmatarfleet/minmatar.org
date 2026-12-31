import { expect, fn, userEvent, waitFor, within } from 'storybook/test'
import PageBar from '@components/page/PageBar.astro'

type Ctx = { canvasElement: HTMLElement }

const bar = (root: HTMLElement) => root.querySelector('#page-bar') as HTMLElement
const open = (root: HTMLElement): boolean => (window as any).Alpine.$data(bar(root)).open
/** What PageHeading, PageFormButton and SaveBar do through `page_bar_members`. */
const send = (name: 'page' | 'work' | 'release', detail: Record<string, unknown>) =>
    window.dispatchEvent(new CustomEvent(`page-bar:${name}`, { detail }))

const report = (run = () => {}) => ({ id: 'form', title: 'Create battle report', fact: '3 killmails', open: true, primary: { label: 'Create report', run } })
const unsaved = (save = () => {}, discard = () => {}) => ({
    id: 'save', title: 'Unsaved changes', dot: true,
    primary: { label: 'Save', run: save }, secondary: { label: 'Discard', run: discard },
})

export default {
    title: 'Page/PageBar',
    component: PageBar,
    parameters: {
        layout: 'fullscreen',
        docs: {
            description: {
                component: [
                    'The one bar at the foot of every page (#4006). `Viewport` renders it once, so a page never does. On phones it is there whenever the page has an action; on desktop it appears once the button beside the title has scrolled away. A page with no action has no bar.',
                    'It shows what the page sends: `PageHeading` moves its buttons in, `PageFormButton` a form\'s button. Unfinished work (`SaveBar`, picked items) takes it over until it is dealt with. To put something new in it, use `page_bar_members` from `src/helpers/page_bar.ts`.',
                    '`switcher` moves between pages like this one, such as a corporation\'s logos. It takes the place of the page\'s name and keeps the bar there. A page fills it with `Viewport`\'s `bar_switcher` slot.',
                    'The default slot floats above it and takes no room: the Deployment Update. Anything else pinned to the foot of the screen keeps `--bottom-bar-height`, which the bar keeps up to date, free at its end.',
                ].join('\n\n'),
            },
        },
    },
}

export const NoAction = {
    name: 'No action, no bar',
    play: async ({ canvasElement }: Ctx) => {
        await expect(open(canvasElement)).toBe(false)
        await expect(bar(canvasElement)).toHaveAttribute('aria-label', 'Page actions')
    },
}

export const PageAction = {
    name: 'The page\'s action',
    play: async ({ canvasElement }: Ctx) => {
        const run = fn()
        send('page', report(run))
        const button = await within(canvasElement).findByRole('button', { name: 'Create report' })
        await expect(bar(canvasElement)).toHaveTextContent('Create battle report')
        await expect(bar(canvasElement)).toHaveTextContent('3 killmails')
        await userEvent.click(button)
        await expect(run).toHaveBeenCalledTimes(1)
    },
}

export const OnScreen = {
    name: 'Hidden while the page\'s own button shows',
    play: async ({ canvasElement }: Ctx) => {
        send('page', report())
        await waitFor(() => expect(open(canvasElement)).toBe(true))
        send('page', { ...report(), open: false })
        await waitFor(() => expect(open(canvasElement)).toBe(false))
    },
}

export const UnsavedChanges = {
    name: 'Unfinished work takes it over',
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const discard = fn()
        send('page', report())
        send('work', unsaved(() => {}, discard))
        await userEvent.click(await canvas.findByRole('button', { name: 'Discard' }))
        await expect(discard).toHaveBeenCalledTimes(1)
        await expect(canvas.getByRole('button', { name: 'Save' })).toBeInTheDocument()
        await expect(bar(canvasElement)).not.toHaveTextContent('Create battle report')
    },
}

export const OwnContent = {
    name: 'Work that draws its own content',
    play: async ({ canvasElement }: Ctx) => {
        const own = canvasElement.querySelector('#page-bar-work') as HTMLElement
        send('page', report())
        // A page teleports this in (CorporationMemberBulkActions).
        own.innerHTML = '<p>2 selected</p><button type="button">Clear</button><button type="button">Copy names</button><button type="button">Export CSV</button>'
        send('work', { id: 'picked', own: true })
        await waitFor(() => expect(own).toBeVisible())
        await expect(within(canvasElement).queryByRole('button', { name: 'Create report' })).toBeNull()
        send('release', { id: 'picked' })
        await waitFor(() => expect(own).not.toBeVisible())
        await expect(await within(canvasElement).findByRole('button', { name: 'Create report' })).toBeVisible()
    },
}

export const Released = {
    name: 'The page\'s action is back after a save',
    play: async ({ canvasElement }: Ctx) => {
        send('page', report())
        send('work', unsaved())
        await waitFor(() => expect(bar(canvasElement)).toHaveTextContent('Unsaved changes'))
        send('release', { id: 'save' })
        await waitFor(() => expect(bar(canvasElement)).toHaveTextContent('Create battle report'))
        await expect(bar(canvasElement)).not.toHaveTextContent('Unsaved changes')
    },
}

export const Switcher = {
    name: 'Moves between pages like this one',
    args: { slots: { switcher: '<nav aria-label="Jump to a corporation"><a href="#rattini">Rattini Tribe</a></nav>' } },
    play: async ({ canvasElement }: Ctx) => {
        const link = within(canvasElement).getByRole('link', { name: 'Rattini Tribe' })
        await expect(link).toBeVisible()
        send('page', { ...report(), open: false })
        await waitFor(() => expect(open(canvasElement)).toBe(true))
        await expect(within(canvasElement).getByText('Create battle report')).not.toBeVisible()
        send('work', unsaved())
        await waitFor(() => expect(link).not.toBeVisible())
        send('release', { id: 'save' })
        await waitFor(() => expect(link).toBeVisible())
    },
}
