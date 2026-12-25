import { expect, within } from 'storybook/test'
import ExportsRun from '@components/blocks/idle_assets/ExportsRun.astro'
import { export_run } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Assets/ExportsRun',
    component: ExportsRun,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: 'Freight › Exports › one offer, for the freighter pilot who made it: who said yes, and whether their contract is there.' } },
    },
    args: { offer: export_run },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Your offer in Hek' })).toBeInTheDocument()
        await expect(canvas.getByRole('heading', { name: '3 of 40 pilots are selling' })).toBeInTheDocument()
        await expect(canvas.getByRole('row', { name: /Mira Tash.*Contract ready/ })).toBeInTheDocument()
        await expect(canvas.getByRole('button', { name: 'Copy the list for Jita' })).toBeInTheDocument()
        await expect(canvas.getByRole('button', { name: 'Stop buying' })).toBeInTheDocument()
    },
}

export const NobodyYet = {
    args: { offer: { ...export_run, selling: 0, sellers: [], ships: [], pays: 0, m3: 0, makes: 0 } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Nobody has said yes yet')).toBeInTheDocument()
        await expect(canvas.queryByRole('button', { name: 'Copy the list for Jita' })).toBeNull()
    },
}

export const Over = {
    args: { offer: { ...export_run, is_open: false }, error: 'Couldn’t stop it. Try again.' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('85% of Jita, over')).toBeInTheDocument()
        await expect(canvas.getByRole('alert')).toBeInTheDocument()
        await expect(canvas.queryByRole('button', { name: 'Stop buying' })).toBeNull()
    },
}
