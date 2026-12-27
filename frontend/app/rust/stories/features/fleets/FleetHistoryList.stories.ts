import { expect, within } from 'storybook/test'
import FleetHistoryList from '@components/blocks/FleetHistoryList.astro'
import { fleet_history, mining_group_history } from '../../../fixtures/features/fleets'

export default {
    title: 'Features/Fleets/FleetHistoryList',
    component: FleetHistoryList,
    parameters: {
        docs: {
            description: {
                component: 'Fleet history (`/fleets/history`, and a campaign\'s Fleets tab): totals, then each fleet with the result it was run for. A mining fleet shows m³, its largest ores and the value; any other shows ISK destroyed and lost.',
            },
        },
    },
    argTypes: {
        history: { control: 'object', description: '`fetch_fleet_history`.' },
        host_group_id: { control: 'number', description: 'The one tribe group the list is narrowed to.' },
        past_30_days: { control: 'boolean', description: 'Off where the list covers more than 30 days.' },
    },
    args: { history: fleet_history, host_group_id: null, past_30_days: true },
}

type Ctx = { canvasElement: HTMLElement }

export const AllFleets = {
    name: 'All fleets',
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Fleets, past 30 days')).toBeInTheDocument()
        await expect(canvas.getByText('1 fleet never started')).toBeInTheDocument()
    },
}

export const MiningGroup = {
    name: "A mining group's list",
    args: { history: mining_group_history, host_group_id: 7 },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('ISK value')).toBeInTheDocument()
    },
}

export const Campaign = {
    name: "A campaign's list",
    args: { past_30_days: false },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Fleets')).toBeInTheDocument()
    },
}

export const Empty = {
    args: { history: { tracked: [], untracked: [], doctrines: {}, fc_metrics: [], results: {} } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No fleets in the past 30 days.')).toBeInTheDocument()
    },
}
