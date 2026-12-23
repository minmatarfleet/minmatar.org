import { expect, within } from 'storybook/test'
import AdminList from '@components/blocks/admin/AdminList.astro'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Admin/AdminList',
    component: AdminList,
    parameters: {
        docs: {
            description: {
                component: 'Rows in Admin that open something: the corporations, tribe groups or campaigns a person can manage.',
            },
        },
    },
    argTypes: {
        rows: { control: false, description: 'Name, short fact, optional picture and the page each row opens.' },
    },
    args: {
        rows: [
            { href: '#rattini', label: 'Rattini Tribe', detail: 'RATTI' },
            { href: '#academy', label: 'Minmatar Fleet Academy' },
        ],
    },
}

export const Default = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: /Rattini Tribe/ })).toHaveAttribute('href', '#rattini')
        await expect(canvas.getAllByRole('link')).toHaveLength(2)
    },
}
