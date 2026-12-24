import { expect, userEvent, waitFor, within } from 'storybook/test'
import AssetsPilots from '@components/blocks/idle_assets/AssetsPilots.astro'
import { answered_pilots, idle_pilots, stagings } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Assets/AssetsPilots',
    component: AssetsPilots,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: 'Whose idle ships or items they are, of an item or under an open line: a tick for each pilot to ask, the ask dialog, and what the asked ones answered.' } },
    },
    args: { pilots: idle_pilots, scope: 'alliance', fields: { by: 'place', key: '1022167642190' }, stagings, id: 'assets-pilots-place-1022167642190' },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const ask = await canvas.findByRole('button', { name: 'Ask 4 pilots' })
        await userEvent.click(canvas.getByRole('checkbox', { name: 'Ask Jorn Vask: 3 Naglfars' }))
        await waitFor(() => expect(ask).toHaveTextContent('Ask 3 pilots'))
        await userEvent.click(ask)
        const dialog = within(document.body)
        await waitFor(() => expect(dialog.getByRole('heading', { name: 'Ask 3 pilots' })).toBeVisible())
        await expect(dialog.getByRole('radio', { name: 'Amamake' })).toBeChecked()
        const form = dialog.getByRole('button', { name: 'Send on Discord' }).closest('form') as HTMLFormElement
        await waitFor(() => expect(new FormData(form).getAll('pilot')).toEqual(['1:19720:1022167642190', '3:19724:1022167642190', '4:19726:1022167642190']))
    },
}

/** Once somebody was asked, nobody is ticked for you. */
export const Answers = {
    args: { pilots: answered_pilots, message: '4 pilots asked.' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        for (const answer of ['Moving them', 'Selling them', 'Keeping them there', 'Asked', '4 pilots asked.']) {
            await expect(canvas.getByText(answer)).toBeInTheDocument()
        }
        await expect(canvas.getAllByRole('checkbox')).toHaveLength(1)
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Tick who to ask' })).toBeDisabled())
    },
}

/** Ticked until our orders have enough. */
export const Items = {
    args: {
        items: true,
        id: 'assets-pilots-item-3057',
        fields: { item: '3057' },
        need: 300,
        stagings: [],
        pilots: idle_pilots.map((pilot, index) => ({ ...pilot, type_id: 3057, type_name: 'Mega Pulse Laser II', count: 210 - index * 20 })),
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('210 in Frarn')).toBeInTheDocument()
        await expect(await canvas.findByRole('button', { name: 'Ask 2 pilots for 400' })).toBeInTheDocument()
    },
}

/** Capitals already at the only staging: nothing to ask. */
export const AtStaging = {
    args: { stagings: [stagings[0]], pilots: idle_pilots.map((pilot) => ({ ...pilot, system_name: stagings[0].name })) },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('checkbox')).toBeNull()
        await expect(canvas.queryByRole('button', { name: /^Ask/ })).toBeNull()
    },
}
