import { expect, within } from 'storybook/test'
import CampaignPeoplePanel from '@components/blocks/CampaignPeoplePanel.astro'
import { people_member, people_public } from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignPeoplePanel',
    component: CampaignPeoplePanel,
    parameters: {
        docs: {
            description: {
                component: [
                    'The campaign People tab on `/campaigns/<slug>/`: who runs it, one group per role, each person with portrait, name and alliance. The API decides what a viewer gets: diplomats for anyone who can read the campaign, coordinators and fleet commanders only for its members (managers, role holders, enlisted pilots).',
                    'Scenarios: a member\'s view with all three groups, an outsider\'s view with diplomats only, and an empty group.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        people: { control: 'object', description: '`/api/campaigns/<slug>/people`.' },
    },
    args: { people: people_member },
}

export const Member = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Coordinators')).toBeVisible()
        await expect(canvas.getByText('Fleet commanders')).toBeVisible()
        await expect(canvas.getByText('Kaa Volkov')).toBeVisible()
        await expect(canvas.getAllByText('Minmatar Fleet Alliance').length).toBeGreaterThan(0)
    },
}

export const Outsider = {
    args: { people: people_public },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Diplomats')).toBeVisible()
        await expect(canvas.queryByText('Coordinators')).toBeNull()
        await expect(canvas.getByText(/Its members also see/)).toBeVisible()
    },
}

export const EmptyGroup = {
    args: { people: { is_member: false, groups: [{ kind: 'diplomat', label: 'Diplomats', people: [] }] } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Nobody yet')).toBeVisible()
    },
}
