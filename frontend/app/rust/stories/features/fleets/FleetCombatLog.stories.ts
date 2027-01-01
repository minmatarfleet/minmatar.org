import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetCombatLog from '@components/blocks/FleetCombatLog.astro'
import { big_fight_log, brawler_log, logistics_log, quiet_log, shared_logs } from '../../../fixtures/features/combat_logs'

export default {
    title: 'Features/Fleets/FleetCombatLog',
    component: FleetCombatLog,
    parameters: {
        docs: {
            description: {
                component: 'The Combat log tab of a finished fleet: damage done and taken, the fight over time, pilots and weapons. A logistics pilot sees repairs in place of damage done. Who may read several picks a pilot at the top.',
            },
        },
    },
    argTypes: {
        log: { control: 'object', description: 'The log shown (CombatLog).' },
        logs: { control: 'object', description: 'Every log of the fleet the viewer may read.' },
        fleet_id: { control: 'number', description: 'The fleet.' },
        mine: { control: 'boolean', description: 'The viewer shared it: they can remove it.' },
        can_share: { control: 'boolean', description: 'They can share more from this fleet.' },
    },
    args: { log: brawler_log, logs: [shared_logs[0]], fleet_id: 3794, mine: true, can_share: true },
}

type Play = { canvasElement: HTMLElement }

export const YourLog = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('43,160')).toBeVisible()
        await expect(canvas.getByText('2 pilots hit')).toBeVisible()
        await expect(canvas.getByText('Rhea Castell, Maller')).toBeVisible()
        await expect(canvas.getByRole('img', { name: 'Damage done and Damage taken over time' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Share another log' })).toBeVisible()
        await expect(canvas.getByText(/^Only you, the Fleet Commander/)).toBeVisible()
    },
}

export const FleetCommanderPicksAPilot = {
    args: { log: logistics_log, logs: shared_logs, mine: false },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        const pilots = within(canvas.getByRole('group', { name: 'Whose log' })).getAllByRole('button')
        await expect(pilots.map((pilot) => pilot.textContent?.trim())).toEqual(['Tarsus Rennir', 'Tor Aldrik', 'Tor Aldrik 2'])
        await expect(pilots[1]).toHaveAttribute('aria-pressed', 'true')
        await expect(within(canvas.getByRole('region', { name: 'Repaired' })).getByText('Bren Hakkar')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Remove log' })).toBeNull()
    },
}

export const ManyPilots = {
    args: { log: big_fight_log },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Pilot Number 11')).not.toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'Show all 24' }))
        await waitFor(() => expect(canvas.getByText('Pilot Number 24')).toBeVisible())
    },
}

export const NoFighting = {
    args: { log: quiet_log },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('No fighting in this log')).toBeVisible()
    },
}
