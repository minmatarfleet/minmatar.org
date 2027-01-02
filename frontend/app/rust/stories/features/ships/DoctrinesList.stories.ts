import { expect, within } from 'storybook/test'
import DoctrinesList from '@components/blocks/DoctrinesList.astro'
import type { PlayArgs } from './_helpers'
import { doctrine_places_deployed, doctrine_places_home, doctrine_places_signed_out } from '../../../fixtures/features/ships'

const [deployed, home] = doctrine_places_deployed
const odd = home.items.slice(0, 3)

export default {
    title: 'Features/Ships/DoctrinesList',
    component: DoctrinesList,
    parameters: {
        docs: {
            description: {
                component: 'One tab of `/ships/doctrines/`: the doctrines flown from one place, all the same size. The page draws the tabs. The scenarios show the home staging and the deployment as a signed-in pilot sees them, the list signed out, an odd number of doctrines on a phone (the last takes the full width) and no doctrines.',
            },
        },
    },
    argTypes: {
        items: { control: 'object', description: 'The doctrines of the open place (`DoctrineListItem[]`, from `fetch_doctrine_list`). `ready` is null signed out.' },
    },
    args: { items: home.items },
}

const tiles = (canvasElement: HTMLElement) => [...canvasElement.querySelectorAll<HTMLElement>('.doctrine-tile')]

export const Home = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('link')).toHaveLength(4)
        await expect(canvas.getAllByText('Ready')).toHaveLength(1)
        await expect(canvas.getAllByText('Not ready')).toHaveLength(3)
        await expect(canvas.getByRole('link', { name: /Rifter Frigate Roam/ }).getAttribute('href')).toBe('/ships/doctrines/12-rifter-frigate-roam/')
    },
}

export const Deployed = {
    args: { items: deployed.items },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(tiles(canvasElement).map((tile) => tile.querySelector('h2')?.textContent)).toEqual(deployed.items.map(({ doctrine }) => doctrine.name))
    },
}

export const SignedOut = {
    args: { items: doctrine_places_signed_out[1].items },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).queryByText(/ready/i)).toBeNull()
    },
}

export const PhoneOddNumber = {
    args: { items: odd },
    globals: { viewport: { value: 'mobile1' } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(tiles(canvasElement)).toHaveLength(3)
    },
}

export const TwoDoctrines = {
    args: { items: doctrine_places_home[0].items },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(tiles(canvasElement)).toHaveLength(2)
    },
}

export const NoDoctrines = {
    args: { items: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No doctrines yet.')).toBeInTheDocument()
        await expect(canvas.getByRole('link')).toHaveAccessibleName('See fittings')
    },
}
