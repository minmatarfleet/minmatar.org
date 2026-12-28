import { expect, userEvent, waitFor, within } from 'storybook/test'
import ProductNames from '@components/blocks/industry/ProductNames.astro'
import { products_names } from '../../../fixtures/features/products'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/ProductNames',
    component: ProductNames,
    parameters: {
        docs: { description: { component: 'A Supply Chain tab without figures: names by the alphabet. Visitors are asked to sign in; a pilot who isn\'t a member only gets the names.' } },
    },
    argTypes: {
        tab: { control: 'select', options: ['ships', 'components', 'materials'], description: 'Which products show.' },
        products: { control: 'object', description: '`ProductListItem[]` from the public products API.' },
        sign_in: { control: 'boolean', description: 'Ask to sign in.' },
    },
    args: { tab: 'ships', products: products_names, sign_in: true },
}

export const SignedOut = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('link').map((link) => link.textContent?.trim())).toEqual(['Bhaalgorn', 'Hurricane', 'Revelation', 'Rifter', 'Typhoon', 'Vexor'])
        await expect(canvas.getByRole('button', { name: 'Sign in with your main character' })).toBeVisible()
        await userEvent.type(canvas.getByRole('searchbox'), 'vex')
        await waitFor(() => expect(canvas.getAllByRole('link')).toHaveLength(1))
    },
}

export const NotAMember = {
    args: { sign_in: false },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('link')).toHaveLength(6)
        await expect(canvas.queryByRole('button', { name: 'Sign in with your main character' })).toBeNull()
    },
}
