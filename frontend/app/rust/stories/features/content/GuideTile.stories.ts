import { expect, within } from 'storybook/test'
import GuideTile from '@components/blocks/guides/GuideTile.astro'

type Play = { canvasElement: HTMLElement }

export default {
    title: 'Features/Content/GuideTile',
    component: GuideTile,
    parameters: {
        docs: {
            description: {
                component: [
                    'A picture tile that opens a guide, a category of guides or a fleet role, with its name at the bottom left. A cover fills the tile and is shaded only behind the name; a fleet role shows its hull and adds a line.',
                    'The Learning Center lays them out with `GuideTiles`, whose `size` sets the columns and the height, and the end of a guide shows two of them. `percent` draws how far the guide has been read on the bottom edge and says it to screen readers.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        href: { control: 'text' },
        name: { control: 'text' },
        line: { control: 'text', description: 'One line under the name (fleet roles).' },
        image: { control: 'text', description: 'The cover, from `cover_tile_image` or `category_tile_image`.' },
        ship_id: { control: 'number', description: 'Shows this hull instead of a cover.' },
        percent: { control: 'number', description: '0 to 100. Nothing is drawn at 0.' },
    },
    args: {
        href: '/learning/guides/faction-warfare-plexing/',
        name: 'Plexing Guide',
        image: '/images/guides/tiles/faction-warfare-plexing.webp',
    },
}

export const Cover = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Plexing Guide' })).toHaveAttribute('href', '/learning/guides/faction-warfare-plexing/')
    },
}

export const FleetRole = {
    args: { name: 'Remote Repair', line: 'Keep the fleet alive', image: undefined, ship_id: 11987 },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Keep the fleet alive')).toBeVisible()
        await expect(canvasElement.querySelector('img')).toHaveAttribute('src', expect.stringContaining('/11987/render'))
    },
}

export const PartRead = {
    args: { percent: 60 },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('link', { name: /60% read/ })).toBeVisible()
    },
}
