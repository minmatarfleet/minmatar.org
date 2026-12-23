import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetBattleReportForm from '@components/blocks/FleetBattleReportForm.astro'
import { fights } from '../../../fixtures/features/after_action'

export default {
    title: 'Features/Fleets/FleetBattleReportForm',
    component: FleetBattleReportForm,
    parameters: {
        docs: {
            description: {
                component: 'The dialog that picks which fights go in a battle report. Every fight starts ticked.',
            },
        },
    },
    argTypes: {
        fights: { control: 'object', description: 'The fleet\'s fights (FleetFights).' },
        fleet_id: { control: 'number', description: 'The fleet.' },
        editor: { control: 'boolean', description: 'Opened from the after action report.' },
    },
    args: { fights, fleet_id: 501 },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        const boxes = canvas.getAllByRole('checkbox')
        await expect(boxes).toHaveLength(3)
        for (const box of boxes) await userEvent.click(box)
        // A battle report needs a fight.
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Make the report' })).toBeDisabled())
        await userEvent.click(boxes[0])
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Make the report' })).toBeEnabled())
    },
}

/** Opened from the report being written: the battle report goes beside its words. */
export const FromTheReport = {
    args: { editor: true },
    play: async ({ canvasElement }: Play) => {
        await expect(canvasElement.querySelector('form')).toHaveAttribute('hx-post', expect.stringContaining('editor=1'))
    },
}
