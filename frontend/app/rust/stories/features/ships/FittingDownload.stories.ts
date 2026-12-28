import { expect, userEvent, waitFor, within } from 'storybook/test'
import FittingDownload from '@components/blocks/FittingDownload.astro'
import type { PlayArgs } from './_helpers'
import { browse_fits_few } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingDownload',
    component: FittingDownload,
    parameters: {
        docs: {
            description: {
                component: 'The icon after share on the title of `/ships/fittings/`: the fits as one XML file, which pyfa and EVE import. It offers the fits FittingBrowser shows now (its `fittings-shown` event says which) and every fit. Structures are never in the file.',
            },
        },
    },
    argTypes: {
        fits: { control: 'object', description: 'Every fit on the site, as FittingBrowser gets them.' },
        area: { control: 'text', description: 'The area the list opens on; null shows no fits.' },
        query: { control: 'text', description: 'The search the list opens with.' },
    },
    args: { fits: browse_fits_few, area: 'solo' },
}

const open = async (canvasElement: HTMLElement) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Download' }))
    return within(canvasElement.ownerDocument.body)
}

export const Area = {
    play: async ({ canvasElement }: PlayArgs) => {
        const page = await open(canvasElement)
        const shown = await page.findByRole('link', { name: 'Shown here (2)' })
        await expect(shown).toHaveAttribute('href', '/api/fittings/fittings.xml?ids=1&ids=2')
        await expect(page.getByRole('link', { name: 'Every fit (3)' })).toHaveAttribute('href', '/api/fittings/fittings.xml')
        window.dispatchEvent(new CustomEvent('fittings-shown', { detail: [3] }))
        await waitFor(() => expect(shown).toHaveTextContent('Shown here (1)'))
    },
}

export const FirstVisit = {
    args: { area: null },
    play: async ({ canvasElement }: PlayArgs) => {
        const page = await open(canvasElement)
        await expect(await page.findByRole('link', { name: 'Every fit (3)' })).toBeVisible()
        await expect(page.queryByRole('link', { name: /Shown here/ })).toBeNull()
    },
}
