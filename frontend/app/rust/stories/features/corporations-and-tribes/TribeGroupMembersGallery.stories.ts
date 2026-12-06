import { expect, within } from 'storybook/test'
import TribeGroupMembersGallery from '@components/blocks/TribeGroupMembersGallery.astro'
import { tribe_group_ranks, tribe_group_roster } from '../../../fixtures/features/corporations-and-tribes'

const PARTIAL = '/partials/tribe_group_members_component/?tribe_id=3&group_id=7'

export default {
    title: 'Features/Corporations and tribes/TribeGroupMembersGallery',
    component: TribeGroupMembersGallery,
    parameters: {
        docs: {
            description: {
                component: 'A tribe group\'s Members tab: active members grouped by rank, with corporation filter chips. For chiefs and the People Team (`rank_editor`, #3317), **Change ranks** shows a rank picker under each member; picking one posts to `tribe_group_members_component?membership=<id>`, which renders the tab again. A chief can\'t give or take a rank with a Discord role (`can_link_roles` false): those options are disabled, and a member holding one has no picker.',
            },
        },
    },
    argTypes: {
        roster: { control: 'object', description: 'GET /api/tribes/{tribe_id}/groups/{id}/roster.' },
        member_count: { control: 'number' },
        is_alliance_member: { control: 'boolean' },
        is_auth: { control: 'boolean' },
        roster_redacted: { control: 'boolean' },
        rank_editor: { control: 'object', description: 'Ranks from GET /api/tribes/groups/{id}/ranks, and the partial; null for other viewers.' },
    },
    args: {
        roster: tribe_group_roster,
        member_count: tribe_group_roster.length,
        is_alliance_member: true,
        is_auth: true,
        rank_editor: null,
    },
}

export const Member = {
    name: 'A member',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: /Strategic FC/ })).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Change ranks' })).toBeNull()
        await expect(canvasElement.querySelectorAll('select')).toHaveLength(0)
    },
}

export const Chief = {
    name: 'A chief changing ranks',
    args: { rank_editor: { ranks: tribe_group_ranks.ranks, can_link_roles: false, partial_url: PARTIAL, editing: true } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Done' })).toBeVisible()
        // A member holding a rank with a Discord role keeps it: the People Team changes it.
        await expect(canvas.getByRole('combobox', { name: 'Rank of Strategic Pilot' })).toBeDisabled()
        await expect(canvas.getByText('Has a Discord role: the People Team changes it.')).toBeVisible()
        const picker = canvas.getByRole('combobox', { name: 'Rank of New Pilot' })
        await expect(picker).toBeEnabled()
        await expect(picker).toHaveValue('')
        await expect(within(picker).getByRole('option', { name: 'Strategic FC (Strategic FC)' })).toBeDisabled()
        await expect(within(picker).getByRole('option', { name: 'Skirmish FC' })).toBeEnabled()
        await expect(picker.closest('form')).toHaveAttribute('hx-post', '/partials/tribe_group_members_component/?tribe_id=3&group_id=7&membership=33')
    },
}

export const PeopleTeam = {
    name: 'The People Team',
    args: { rank_editor: { ranks: tribe_group_ranks.ranks, can_link_roles: true, partial_url: PARTIAL, editing: true } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const picker = canvas.getByRole('combobox', { name: 'Rank of Strategic Pilot' })
        await expect(picker).toBeEnabled()
        await expect(picker).toHaveValue('21')
        await expect(within(picker).getByRole('option', { name: 'Strategic FC (Strategic FC)' })).toBeEnabled()
    },
}

export const ChangeRefused = {
    name: 'A change the API refused',
    args: {
        rank_editor: {
            ranks: tribe_group_ranks.ranks,
            can_link_roles: false,
            partial_url: PARTIAL,
            editing: true,
            status: { kind: 'error', message: 'Only the People Team can give or take a rank with a Discord role.' },
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Only the People Team can give or take a rank with a Discord role.')
    },
}
