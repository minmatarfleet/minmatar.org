import { expect, within } from 'storybook/test'
import AssetsShips from '@components/blocks/idle_assets/AssetsShips.astro'
import { hull_ships, pilot_ships } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Assets/AssetsShips',
    component: AssetsShips,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: 'The ships under an open line of an Assets list: what, where, why it is idle and whose it is.' } },
    },
    args: { ships: { ships: pilot_ships, more: 0, askable: 3 }, query: { tab: 'corporation', by: 'pilot', find: '' }, group: 1 },
}

/** Under a pilot, each of their characters has its own heading, the main first. */
export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const [main, alt] = [canvas.getByText('Mira Tash'), canvas.getByText('Mira Hauls')]
        await expect(main.compareDocumentPosition(alt) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
        await expect(canvas.getByText('Never used')).toBeInTheDocument()
        await expect(canvas.getByRole('button', { name: 'Ask about 3 idle ships' })).toBeInTheDocument()
    },
}

/** All on the main: the line above already names them. */
export const OnlyTheMain = {
    args: { ships: { ships: pilot_ships.slice(1), more: 0, askable: 1 } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByText('Mira Tash')).toBeNull()
    },
}

/** Under a ship, each row is a person. */
export const WhoHasOne = {
    args: { ships: { ships: hull_ships, more: 40, askable: 0 }, query: { tab: 'alliance', by: 'ship', find: '' } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('Teo Harrow’s alt')[0]).toBeInTheDocument()
        await expect(canvas.getAllByText('Black Kite')[0]).toBeInTheDocument()
        await expect(canvas.queryByRole('button')).toBeNull()
    },
}

export const Place = {
    args: { query: { tab: 'mine', by: 'place', find: '' }, ships: { ships: pilot_ships, more: 0, askable: 0 } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getAllByText('Mira Tash')).toHaveLength(2)
    },
}
