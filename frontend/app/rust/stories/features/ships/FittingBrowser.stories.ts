import { expect, userEvent, waitFor, within } from 'storybook/test'
import FittingBrowser from '@components/blocks/FittingBrowser.astro'
import type { PlayArgs } from './_helpers'
import { browse_fits_few, browse_fits_many } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingBrowser',
    component: FittingBrowser,
    parameters: {
        docs: {
            description: {
                component: 'The body of `/ships/fittings/`: the fits of one area, new player friendly first. It opens on Solo, then on the last area picked. An area with many fits also asks for a ship size. FittingSearch on its first line looks in every area and shows the style and ship class it matched. Four areas are tabs and the rest are in More. Each fit is a FittingBrowseCard, filled by the ship\'s art, four in a row and two on a phone: the whole card opens the page\'s FittingView.',
            },
        },
    },
    argTypes: {
        fits: { control: 'object', description: 'Every fit on the site (`BrowseFit[]`, from `browse_fits`), in list order.' },
        area: { control: 'text', description: 'The area it opens on.' },
        query: { control: 'text', description: 'The search it opens with, from the URL.' },
    },
    args: { fits: browse_fits_few, area: 'solo' },
}

const search = (text: string) => window.dispatchEvent(new CustomEvent('fitting-search', { detail: text }))
const shown = (canvasElement: HTMLElement) =>
    within(canvasElement).queryAllByRole('heading', { level: 2 }).map((title) => title.textContent)

export const Area = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(shown(canvasElement)).toEqual(['AC Rifter', 'Kite Tristan'])
        await expect(canvas.queryByRole('group', { name: 'Ship size' })).toBeNull()
        await expect(canvas.getByRole('link', { name: 'AC Rifter' })).toHaveAttribute('href', '/ships/fittings/normal/1-nvy-ac-rifter/')
    },
}

export const ManyFits = {
    args: { fits: browse_fits_many },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(shown(canvasElement)).toHaveLength(12)
        await userEvent.click(canvas.getByRole('radio', { name: /Cruiser/ }))
        await waitFor(() => expect(shown(canvasElement)).toEqual(['Blaster Vexor', 'Neut Vexor']))
        await expect(canvas.getByRole('radio', { name: /Cruiser/ })).toBeChecked()
        // On a phone the size is one button, named after what is picked. A search looks at every size.
        const button = canvasElement.querySelector('.filter-line__button')!
        await waitFor(() => expect(button).toHaveTextContent(/Cruiser\s*2/))
        await expect(button).toHaveClass('is-active')
        search('rifter')
        await waitFor(() => expect(canvas.queryByRole('radio', { name: /Cruiser/ })).toBeNull())
        search('')
    },
}

// Two to a row on a phone. An odd new player fit fills its row, also after the size filter hides others.
export const Phone = {
    args: { fits: browse_fits_many },
    globals: { viewport: { value: 'mobile1' } },
    play: async ({ canvasElement }: PlayArgs) => {
        if (window.innerWidth > 768) return
        const rifter = within(canvasElement).getByRole('heading', { name: 'AC Rifter' }).closest('li')!
        const tristan = within(canvasElement).getByRole('heading', { name: 'Kite Tristan' }).closest('li')!
        await waitFor(() => expect(rifter.offsetWidth).toBeGreaterThan(tristan.offsetWidth * 2))
        search('rifter')
        await waitFor(() => expect(rifter.offsetWidth).toBeLessThan(canvasElement.offsetWidth / 2))
        search('')
    },
}

export const Search = {
    args: { query: 'kite frigate' },
    play: async ({ canvasElement }: PlayArgs) => {
        await waitFor(() => expect(shown(canvasElement)).toEqual(['Kite Tristan']))
        await waitFor(() => expect([...canvasElement.querySelectorAll('.fitting-card:not([hidden]) b')].map((match) => match.textContent)).toEqual(['Kite', 'frigate']))
        // A search covers every area, so none is the current one until it is cleared.
        await waitFor(() => expect(canvasElement.querySelector('.section-tab[aria-current]')).toBeNull())
        search('')
        await waitFor(() => expect(canvasElement.querySelector('.section-tab[aria-current]')).toHaveTextContent('Solo'))
    },
}

export const NoMatch = {
    args: { query: 'avatar' },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(shown(canvasElement)).toEqual([])
        await waitFor(() => expect(within(canvasElement).getByText('No fits match “avatar”.')).toBeVisible())
    },
}

export const EmptyArea = {
    args: { area: 'structures' },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('No structure fits yet.')).toBeVisible()
    },
}
