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
                component: 'A tribe group\'s Members tab: active members grouped by rank, with corporation filter chips. For chiefs and the People Team (`rank_editor`, #3317), **Change ranks** shows a rank picker under each member; picking one posts to `tribe_group_members_component?membership=<id>`, which renders the tab again. A chief can\'t give a rank with a Discord role (`can_link_roles` false): those options are disabled, except the one a member already holds. A chief can take a member off it (to No rank or a rank without a role), and a hint says only the People Team gives it back.',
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
        // A chief can take a member off a rank with a Discord role, but not give it back.
        const holder = canvas.getByRole('combobox', { name: 'Rank of Strategic Pilot' })
        await expect(holder).toBeEnabled()
        await expect(holder).toHaveValue('21')
        await expect(holder).toHaveAccessibleDescription('Has a Discord role. Only the People Team can give it back.')
        await expect(within(holder).getByRole('option', { name: 'No rank' })).toBeEnabled()
        await expect(within(holder).getByRole('option', { name: 'Skirmish FC' })).toBeEnabled()
        const picker = canvas.getByRole('combobox', { name: 'Rank of New Pilot' })
        await expect(picker).toBeEnabled()
        await expect(picker).toHaveValue('')
        await expect(within(picker).getByRole('option', { name: 'Strategic FC (Strategic FC)' })).toBeDisabled()
        await expect(within(picker).getByRole('option', { name: 'Skirmish FC' })).toBeEnabled()
        await expect(picker.closest('form')).toHaveAttribute('hx-post', '/partials/tribe_group_members_component/?tribe_id=3&group_id=7&membership=33')
    },
}

export const FleetCommandersRankEditor = {
    name: 'Fleet Commanders: Done reloads the tiers',
    args: { rank_editor: { ranks: tribe_group_ranks.ranks, can_link_roles: false, partial_url: `${PARTIAL}&view=commanders`, editing: true, reload_on_done: true } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        // One Done, which reloads the page; no toggle back to Change ranks.
        const done = canvas.getByRole('button', { name: 'Done' })
        await expect(done).toHaveAttribute('x-on:click', 'window.location.reload()')
        await expect(canvas.queryByRole('button', { name: 'Change ranks' })).toBeNull()
        await expect(canvas.getByRole('combobox', { name: 'Rank of New Pilot' })).toBeVisible()
        await expect(canvas.getByRole('combobox', { name: 'Rank of New Pilot' }).closest('form'))
            .toHaveAttribute('hx-post', '/partials/tribe_group_members_component/?tribe_id=3&group_id=7&view=commanders&membership=33')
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
            status: { kind: 'error', message: 'Only the People Team can give a rank with a Discord role.' },
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Only the People Team can give a rank with a Discord role.')
    },
}
