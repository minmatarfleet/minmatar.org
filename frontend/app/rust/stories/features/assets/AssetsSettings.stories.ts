import { expect, within } from 'storybook/test'
import AssetsSettings from '@components/blocks/idle_assets/AssetsSettings.astro'
import { organizers } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Assets/AssetsSettings',
    component: AssetsSettings,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: '`/assets/settings/` for superusers: who sees what, and the organizers.' } },
    },
    args: { organizers },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Jorn Vask')).toBeInTheDocument()
        await expect(canvas.getAllByRole('button', { name: /Remove/ })).toHaveLength(3)
        await expect(canvas.getByRole('textbox', { name: 'Pilot name' })).toBeRequired()
    },
}

export const Nobody = {
    args: { organizers: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByRole('button', { name: /Remove/ })).toBeNull()
    },
}

export const NotFound = {
    args: { typed: 'Mira Tsh', error: 'No pilot of ours has a main with that name.' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('No pilot of ours')
        await expect(canvas.getByRole('textbox', { name: 'Pilot name' })).toHaveValue('Mira Tsh')
    },
}
