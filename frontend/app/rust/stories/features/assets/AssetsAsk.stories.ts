import { expect, within } from 'storybook/test'
import AssetsAsk from '@components/blocks/idle_assets/AssetsAsk.astro'
import { lasers_ask, revelation_ask } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Assets/AssetsAsk',
    component: AssetsAsk,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: 'On top of Assets › Idle: what a CEO, director or organizer asks of the pilot, and the answers.' } },
    },
    args: { ask: revelation_ask },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Can you bring your Revelation to Amamake?' })).toBeInTheDocument()
        await expect(canvas.getAllByRole('button').map((button) => button.textContent?.trim())).toEqual(['I’ll move it', 'I’ll sell it', 'Keep it in Frarn'])
    },
}

export const Items = {
    args: { ask: lasers_ask },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Can you sell us your 210 Mega Pulse Laser II?' })).toBeInTheDocument()
        await expect(canvas.queryByRole('button', { name: /move/ })).toBeNull()
    },
}

/** A staging the pilot may not know about is only "staging". */
export const HiddenStaging = {
    args: { ask: { ...revelation_ask, count: 2, to_system: null, from_system: null, note: '' } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Can you bring your 2 Revelations to staging?' })).toBeInTheDocument()
        await expect(canvas.getByRole('button', { name: 'Keep them there' })).toBeInTheDocument()
    },
}
