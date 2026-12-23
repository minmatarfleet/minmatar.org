import { expect, within } from 'storybook/test'
import AdminList from '@components/blocks/admin/AdminList.astro'
import { admin_campaigns, admin_corporations } from '../../../fixtures/features/admin'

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
        rows: admin_campaigns,
    },
}

export const Campaigns = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: /Amamake Push/ })).toHaveTextContent('Active')
        await expect(canvas.getAllByRole('link')).toHaveLength(2)
    },
}

export const WithLogos = {
    args: { rows: admin_corporations },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'Rattini Tribe' })).toHaveAttribute('href', '#rattini')
        await expect(canvasElement.querySelectorAll('img')).toHaveLength(2)
    },
}
