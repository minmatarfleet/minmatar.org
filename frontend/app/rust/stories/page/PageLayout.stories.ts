import { expect, within } from 'storybook/test'
import PageLayout from '@components/page/PageLayout.astro'
import Button from '@components/blocks/Button.astro'
import Input from '@components/blocks/Input.astro'

type Ctx = { canvasElement: HTMLElement }

const TABS = [
    { id: 'active', label: 'Active', href: '/intel/timers/active/' },
    { id: 'history', label: 'History', href: '/intel/timers/history/' },
]
const button = (label: string) => ({ component: Button, props: { variant: 'primary', size: 'sm' }, slots: { default: label } })

const heading = (root: HTMLElement, name: string) => within(root).getByRole('heading', { level: 1, name })
/** In the page's order, wherever it is drawn. */
const comes_before = (first: Element, second: Element) =>
    Boolean(first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING)

export default {
    title: 'Page/PageLayout',
    component: PageLayout,
    parameters: {
        layout: 'fullscreen',
        docs: {
            description: {
                component: [
                    'The layout of a page (#4006). Pick one of five by what the page is for: `list` to pick from many, `item` for everything about one thing, `form` to fill in, `guide` to read, `menu` to pick where to go. All five have the same header at the same height, the same column and the same space under the tabs.',
                    '`primary` is the page\'s one red button and `secondary` at most one grey one; both also feed the bottom bar (`PageBar`). `toolbar` and `count` are a list\'s first line. `aside` is the second column: a form\'s result or a guide\'s contents. Everything else is a quiet link in `foot`.',
                    'Settings pages keep `SettingsLayout`. Home, the corporation slideshow, the quiz and the monthly reports keep their own.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        layout: { control: 'select', options: ['list', 'item', 'form', 'guide', 'menu'], description: 'What the page is for.' },
        title: { control: 'text', description: 'The page title.' },
        tabs: { control: 'object', description: 'Sibling pages, from `helpers/page_tabs.ts`.' },
        tabs_label: { control: 'text', description: 'Accessible name of the tabs.' },
        active_tab: { control: 'text', description: 'Id of the active tab, when the path can\'t tell.' },
        bar_title: { control: 'text', description: 'What the bottom bar calls the page; the title by default.' },
        foot_label: { control: 'text', description: 'A label before the foot links, such as "Admin tools".' },
    },
}

export const List = {
    args: {
        layout: 'list',
        title: 'Structure timers',
        tabs: TABS,
        tabs_label: 'Structure timer pages',
        active_tab: 'active',
        slots: {
            primary: button('Add timer'),
            toolbar: { component: Input, props: { type: 'search', placeholder: 'Search timers', size: 'sm' } },
            count: '3 timers',
            default: '<ul><li>Amamake</li><li>Huola</li><li>Siseide</li></ul>',
            foot: '<a href="/intel/">All intel</a>',
        },
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const tab = canvas.getAllByRole('link', { name: 'Active' })[0]
        const search = canvas.getByPlaceholderText('Search timers')
        await expect(comes_before(heading(canvasElement, 'Structure timers'), tab)).toBe(true)
        await expect(comes_before(tab, search)).toBe(true)
        await expect(comes_before(search, canvas.getByText('Amamake'))).toBe(true)
        await expect(comes_before(canvas.getByText('Siseide'), canvas.getByRole('link', { name: 'All intel' }))).toBe(true)
    },
}

export const Item = {
    name: 'One thing',
    args: {
        layout: 'item',
        title: 'Order 214',
        slots: { primary: button('Take items'), default: '<p>40 Hurricanes for Amamake</p>' },
    },
    play: async ({ canvasElement }: Ctx) => {
        await expect(heading(canvasElement, 'Order 214')).toBeInTheDocument()
        await expect(within(canvasElement).queryByRole('navigation', { name: 'Structure timer pages' })).toBeNull()
    },
}

export const Form = {
    args: {
        layout: 'form',
        title: 'Create battle report',
        slots: {
            default: '<label for="story-links">Killmail links</label> <textarea id="story-links"></textarea>',
            aside: '<h2>Preview</h2><p>Nothing yet.</p>',
        },
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(comes_before(canvas.getByLabelText('Killmail links'), canvas.getByRole('heading', { name: 'Preview' }))).toBe(true)
    },
}

export const Guide = {
    args: {
        layout: 'guide',
        title: 'Your first fleet',
        slots: {
            default: '<h2 id="undock">Undock</h2><p>Join the voice channel first.</p>',
            aside: '<nav aria-label="Contents"><a href="#undock">Undock</a></nav>',
        },
    },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('navigation', { name: 'Contents' })).toBeInTheDocument()
    },
}

export const Menu = {
    name: 'Menu page',
    args: {
        layout: 'menu',
        title: 'Market',
        slots: { default: '<a href="/market/contracts/">Contracts</a> <a href="/market/ops/">Market seeding</a>' },
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(heading(canvasElement, 'Market')).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: 'Contracts' })).toBeInTheDocument()
        await expect(canvasElement.querySelector('.page-heading__actions')).toBeNull()
        await expect(canvasElement.querySelector('.page-foot')).toBeNull()
    },
}
