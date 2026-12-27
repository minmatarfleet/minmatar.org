import { expect, within } from 'storybook/test'
import AssetsShips from '@components/blocks/idle_assets/AssetsShips.astro'
import { pilot_ships } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Assets/AssetsShips',
    component: AssetsShips,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: 'The ships under an open line of an Assets list: what, where and why it is idle.' } },
    },
    args: { ships: { ships: pilot_ships, more: 0, askable: 3 }, query: { tab: 'corporation', find: '' }, group: 1 },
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

/** On Mine the line is the character. More ships than it lists say so. */
export const Mine = {
    args: { ships: { ships: pilot_ships, more: 40, askable: 0 }, query: { tab: 'mine', find: '' } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByText('Mira Tash')).toBeNull()
        await expect(canvas.queryByRole('button')).toBeNull()
    },
}
