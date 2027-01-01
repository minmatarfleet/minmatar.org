import { expect } from 'storybook/test'
import MemberDetail from '@components/blocks/corporation_members/MemberDetail.astro'
import { group_corporation_members } from '@helpers/corporations/detail'
import { flagged_dual_citizen, linked_dual_citizen, member_insights, roster_member } from '../../../fixtures/features/corporation-members'

type Ctx = { canvasElement: HTMLElement }

const row = (overrides: Partial<Parameters<typeof roster_member>[0]> = {}) => group_corporation_members([
    roster_member({
        character_id: 2112000001,
        character_name: 'Sorenis Dax',
        fleets_90d: 48,
        kills_90d: 601,
        voice_hours_90d: 101,
        has_alliance_history: true,
        ...overrides,
    }),
])[0]

export default {
    title: 'Features/Corporations and tribes/MemberDetail',
    component: MemberDetail,
    parameters: {
        docs: {
            description: {
                component: 'A pilot opened on the corp Members tab: how they compare with active pilots, their characters, ships, history and kills over 90 days, and what can be done. Sections fold on phones.',
            },
        },
    },
    args: {
        row: row(),
        insights: member_insights(),
        corporation_id: 1,
        focus: 'pvp',
        url: '/partials/corporation_member_insights_component/?corporation_id=1&character_id=1',
        target: '#member-detail-1',
    },
}

export const Active = {
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement).toHaveTextContent('Well above')
        await expect(canvasElement).toHaveTextContent('42 of 44 on doctrine')
        await expect(canvasElement).toHaveTextContent('Make alumni')
    },
}

/** Flagged, and they answered that they aren't one. */
export const DualCitizenNotLinked = {
    args: { insights: member_insights({ dual_citizen: { flag: { ...flagged_dual_citizen, answered: true, answer: 'I left them in November.' }, can_change: true } }) },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement).toHaveTextContent('Dual citizen character not linked')
        await expect(canvasElement).toHaveTextContent('Told us in voice they also fly in another alliance. By Edda Karst.')
        await expect(canvasElement).toHaveTextContent("Sorenis Dax says they aren't a dual citizen: I left them in November.")
        await expect(canvasElement).toHaveTextContent('Not a dual citizen')
    },
}

export const DualCitizenLinked = {
    args: { insights: member_insights({ dual_citizen: { flag: { ...linked_dual_citizen, assistant: 'Claude' }, can_change: false } }) },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement).toHaveTextContent('Ivo Marr')
        await expect(canvasElement).toHaveTextContent('By Edda Karst, with Claude.')
        await expect(canvasElement).not.toHaveTextContent('Not a dual citizen')
    },
}

export const OnLeave = {
    args: {
        row: row({ community_status: 'on_leave' }),
        insights: member_insights({ community_status: 'on_leave', status_actions: ['restore'], restore_status: 'trial' }),
    },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement).toHaveTextContent('Back to trial')
        await expect(canvasElement).not.toHaveTextContent('Make alumni')
    },
}

export const Mining = {
    args: {
        focus: 'mining',
        row: row({ mined_m3_90d: 3_600_000, mining_days_90d: 21, mining_fleets_90d: 4, buyback_isk_90d: 2_700_000_000, buyback_contracts_90d: 9 }),
    },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement).toHaveTextContent('3.6M m³')
    },
}

export const NoActions = {
    name: 'A viewer who can only look',
    args: { insights: member_insights({ status_actions: [] }) },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement).toHaveTextContent('Copy name')
        await expect(canvasElement).not.toHaveTextContent('Put on leave')
    },
}
