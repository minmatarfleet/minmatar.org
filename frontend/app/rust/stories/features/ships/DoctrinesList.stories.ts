import { expect, waitFor, within } from 'storybook/test'
import DoctrinesList from '@components/blocks/DoctrinesList.astro'
import type { PlayArgs } from './_helpers'
import { doctrine_places_deployed, doctrine_places_home, doctrine_places_signed_out } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/DoctrinesList',
    component: DoctrinesList,
    parameters: {
        docs: {
            description: {
                component: 'The body of `/ships/doctrines/`: every doctrine on one page, the deployed ones first and larger inside one red outline. DoctrineSearch above it filters by doctrine or ship, and a match by ship shows that ship. The scenarios show a signed-in pilot\'s view, the same signed out, a search by ship, one with no match, no deployment and no doctrines.',
            },
        },
    },
    argTypes: {
        places: { control: 'object', description: 'The doctrines by where they are flown from (`DoctrinePlace[]`, from `fetch_doctrine_list`). `ready` is null signed out, `name` null when the viewer may not be told where a deployment is.' },
    },
    args: { places: doctrine_places_deployed },
}

const search = (text: string) => window.dispatchEvent(new CustomEvent('doctrine-search', { detail: text }))
const shown = (canvasElement: HTMLElement) =>
    within(canvasElement).queryAllByRole('heading', { level: 2 }).map((title) => title.firstChild?.textContent?.trim())

export const DeployedAndHome = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        const deployed = canvas.getByRole('region', { name: 'Deployed to Providence' })
        await expect(within(deployed).getAllByRole('link')).toHaveLength(2)
        await expect(canvas.getAllByRole('link')).toHaveLength(6)
        await expect(canvas.getAllByText('Ready')).toHaveLength(2)
        await expect(canvas.getAllByText('Not ready')).toHaveLength(4)
        await expect(canvas.getByRole('link', { name: /Rifter Frigate Roam/ }).getAttribute('href')).toBe('/ships/doctrines/12-rifter-frigate-roam/')
    },
}

export const SignedOut = {
    args: { places: doctrine_places_signed_out },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('region', { name: 'Deployed' })).toBeVisible()
        await expect(canvas.queryByText(/ready/i)).toBeNull()
    },
}

export const SearchByShip = {
    play: async ({ canvasElement }: PlayArgs) => {
        search('scimitar')
        await waitFor(() => expect(shown(canvasElement)).toEqual(['Hurricane Autocannon Fleet']))
        // The ship that matched, not the doctrine's own.
        const picture = canvasElement.querySelector('.doctrine-tile img') as HTMLImageElement
        await waitFor(() => expect(picture.getAttribute('src')).toContain('/11978/'))
        search('')
        await waitFor(() => expect(shown(canvasElement)).toHaveLength(6))
        await waitFor(() => expect(picture.getAttribute('src')).not.toContain('/11978/'))
        search('Rifter FRIGATE')
        await waitFor(() => expect(shown(canvasElement)).toEqual(['Rifter Frigate Roam']))
        await waitFor(() => expect(within(canvasElement).queryByRole('region')).toBeNull())
    },
}

export const NoMatch = {
    play: async ({ canvasElement }: PlayArgs) => {
        search('avatar')
        await waitFor(() => expect(shown(canvasElement)).toEqual([]))
        await expect(within(canvasElement).getByText('No doctrine or ship by that name.')).toBeVisible()
    },
}

export const NothingDeployed = {
    args: { places: doctrine_places_home },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).queryByRole('region')).toBeNull()
        await expect(within(canvasElement).getAllByRole('link')).toHaveLength(2)
    },
}

export const NoDoctrines = {
    args: { places: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No doctrines yet.')).toBeInTheDocument()
        await expect(canvas.getByRole('link')).toHaveAccessibleName('See fittings')
    },
}
