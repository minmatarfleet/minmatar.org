import { expect, within } from 'storybook/test'
import DoctrineSwitcher from '@components/blocks/DoctrineSwitcher.astro'
import type { PlayArgs } from './_helpers'
import { doctrine_places_deployed, doctrine_places_home, doctrine_places_signed_out } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/DoctrineSwitcher',
    component: DoctrineSwitcher,
    parameters: {
        docs: {
            description: {
                component: 'The row at the bottom of a doctrine\'s page that moves between doctrines, under a bracket for each place they are flown from. The open one is in color. The scenarios show two places, a deployment the viewer may not be told about, one place, and a phone, where the row slides and stops with a doctrine cut off at the edge.',
            },
        },
    },
    argTypes: {
        places: { control: 'object', description: 'The doctrines by where they are flown from (`DoctrinePlace[]`, from `fetch_doctrine_switcher`).' },
        current_id: { control: 'number', description: 'The id of the open doctrine.' },
    },
    args: { places: doctrine_places_deployed, current_id: 12 },
}

export const TwoPlaces = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(within(canvas.getByRole('group', { name: 'Providence' })).getAllByRole('link')).toHaveLength(2)
        await expect(within(canvas.getByRole('group', { name: 'Amamake' })).getAllByRole('link')).toHaveLength(4)
        const open = canvas.getAllByRole('link').filter((link) => link.getAttribute('aria-current') === 'page')
        await expect(open.map((link) => link.textContent?.trim())).toEqual(['Rifter Frigate Roam'])
    },
}

export const HiddenDeployment = {
    args: { places: doctrine_places_signed_out },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('group', { name: 'Deployed' })).toBeVisible()
        await expect(canvasElement.textContent).not.toContain('Providence')
    },
}

export const OnePlace = {
    args: { places: doctrine_places_home },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getAllByRole('group')).toHaveLength(1)
    },
}

export const Phone = {
    decorators: [(Story: () => unknown) => `<div style="width: 390px; max-width: 100%">${Story()}</div>`],
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('navigation', { name: 'Other doctrines' })).toBeVisible()
    },
}
