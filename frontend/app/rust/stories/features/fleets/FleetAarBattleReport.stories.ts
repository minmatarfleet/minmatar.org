import { expect, within } from 'storybook/test'
import FleetAarBattleReport from '@components/blocks/FleetAarBattleReport.astro'
import { battle_report } from '../../../fixtures/features/after_action'

export default {
    title: 'Features/Fleets/FleetAarBattleReport',
    component: FleetAarBattleReport,
    parameters: {
        docs: {
            description: {
                component: 'The battle report on the report being written, beside its words: make one, or remove it.',
            },
        },
    },
    argTypes: {
        fleet_id: { control: 'number', description: 'The fleet.' },
        battle_report: { control: 'object', description: 'The battle report on it (FleetAarBattleReport).' },
        can_make: { control: 'boolean', description: 'The fleet has fights to make one from.' },
    },
    args: { fleet_id: 501, battle_report, can_make: true },
}

type Play = { canvasElement: HTMLElement }

export const Made = {
    decorators: [(story: () => string) => `<div x-data="{ battle_report: true }">${story()}</div>`],
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Siseide, Amamake')).toBeInTheDocument()
    },
}

export const None = {
    args: { battle_report: null },
    decorators: [(story: () => string) => `<div x-data="{ battle_report: true }">${story()}</div>`],
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Make a battle report' })).toBeInTheDocument()
    },
}
