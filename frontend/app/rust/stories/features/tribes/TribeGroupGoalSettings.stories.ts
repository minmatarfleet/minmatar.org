import { expect } from 'storybook/test'
import TribeGroupGoalSettings from '@components/blocks/TribeGroupGoalSettings.astro'
import { mining_goals, mining_goals_empty } from '../../../fixtures/features/mining'

export default {
    title: 'Features/Tribes/TribeGroupGoalSettings',
    component: TribeGroupGoalSettings,
    parameters: {
        docs: {
            description: {
                component: "Settings tab, Monthly goal: the Mining group's chiefs confirm the proposed number or change it.",
            },
        },
    },
    args: {
        partial_url: '/partials/tribe_group_settings_component?section=goal&tribe_id=2&group_id=6',
        data: mining_goals,
    },
}

type Play = { canvasElement: HTMLElement }

export const ProposalWaiting = {
    play: async ({ canvasElement }: Play) => {
        const inputs = [...canvasElement.querySelectorAll('input')].map((input) => input.value)
        await expect(inputs).toEqual(['220', '225'])
        await expect(canvasElement.textContent).toContain('Confirm goal')
        await expect(canvasElement.textContent).toContain('plus 5% = 225M')
        await expect(canvasElement.textContent).not.toContain('No proposal yet')
    },
}

export const NothingProposed = {
    args: { data: mining_goals_empty },
    play: async ({ canvasElement }: Play) => {
        await expect(canvasElement.textContent).toContain('No proposal yet. Type a number.')
    },
}

export const Refused = {
    args: { status: { kind: 'error', message: 'Not saved: Set the goal for this month or next month.' } },
    play: async ({ canvasElement }: Play) => {
        await expect(canvasElement.textContent).toContain('Not saved')
    },
}
