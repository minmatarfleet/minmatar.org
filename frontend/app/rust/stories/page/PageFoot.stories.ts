import { expect, within } from 'storybook/test'
import PageFoot from '@components/page/PageFoot.astro'

export default {
    title: 'Page/PageFoot',
    component: PageFoot,
    parameters: {
        docs: {
            description: {
                component: [
                    'Quiet links at the foot of a page (#3619): admin and chief tools such as "View all SRP", rename or archive, kept out of the page header. Each opens a dialog or goes to its own page.',
                    'Renders nothing when the slot is empty (so no story shows it), so a page can gate each link without wrapping the whole row. `label` names the row ("Admin tools" by default).',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        label: { control: 'text', description: 'The row\'s label and accessible name.' },
    },
    args: {
        slots: { default: '<a href="/ships/srp/?all=1">View all SRP</a><a href="/ships/srp/settings/">SRP settings</a>' },
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('navigation', { name: 'Admin tools' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'View all SRP' })).toHaveAttribute('href', '/ships/srp/?all=1')
    },
}

export const ChiefTools = {
    args: {
        label: 'Chief tools',
        slots: { default: '<a href="#rename">Rename group</a><a href="#archive">Archive group</a>' },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('navigation', { name: 'Chief tools' })).toBeVisible()
        await expect(canvas.getAllByRole('link')).toHaveLength(2)
    },
}

export const WithButton = {
    args: {
        label: 'Chief tools',
        slots: { default: '<button type="button">Archive group</button>' },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Archive group' })).toBeVisible()
        await expect(canvas.getByText('Chief tools')).toBeVisible()
    },
}
