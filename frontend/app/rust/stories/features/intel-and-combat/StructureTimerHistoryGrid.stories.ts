import { expect, within } from 'storybook/test'
import StructureTimerHistoryGrid from '@components/blocks/structures/StructureTimerHistoryGrid.astro'
import { timers_history } from '../../../fixtures/features/intel-and-combat'

export default {
    title: 'Features/Intel and combat/StructureTimerHistoryGrid',
    component: StructureTimerHistoryGrid,
    parameters: {
        docs: {
            description: {
                component: [
                    'Past structure timers on `/intel/timers/history/`, one compact row each: EVE time, system and structure (with a Verified tag), structure type with its icon, owner corporation and timer state.',
                    'Scenarios: a typical history and the empty list.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        structure_timers: { control: 'object', description: 'Past timers from the API, newest first, mapped to the UI shape.' },
    },
    args: { structure_timers: timers_history },
}

type Ctx = { canvasElement: HTMLElement }

export const Typical = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('table')).toBeVisible()
        await expect(canvas.getAllByRole('row')).toHaveLength(4)
        await expect(canvas.getByText('Old Anchor', { exact: false })).toBeVisible()
        await expect(canvas.getByText('Verified')).toBeVisible()
        await expect(canvas.queryByText('Expired')).toBeNull()
    },
}

export const Empty = {
    args: { structure_timers: [] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No structure timers found')).toBeVisible()
        await expect(canvas.queryByRole('table')).toBeNull()
    },
}
