import { expect, within } from 'storybook/test'
import TribeGroupRanksEditor from '@components/blocks/TribeGroupRanksEditor.astro'
import { tribe_group_ranks } from '../../../fixtures/features/corporations-and-tribes'

const PARTIAL = '/partials/tribe_group_settings_component/?section=ranks&tribe_id=3&group_id=7'

export default {
    title: 'Features/Corporations and tribes/TribeGroupRanksEditor',
    component: TribeGroupRanksEditor,
    parameters: {
        docs: {
            description: {
                component: 'A tribe group\'s ranks on its Chiefs tab, for its chiefs (#3001): name and order each rank, add one, rename, remove one (asks first and says how many members hold it). Giving a rank a Discord role, taking it off (its own button, which asks first) and removing a rank that has one are for the People Team (`can_link_roles`); chiefs see the role. A rank that had a role offers that same role back. Each row is its own htmx form posting to `tribe_group_settings_component?section=ranks`.',
            },
        },
    },
    argTypes: {
        data: { control: 'object', description: 'GET /api/tribes/groups/{id}/ranks.' },
        partial_url: { control: 'text' },
        status: { control: 'object' },
    },
    args: { data: tribe_group_ranks, partial_url: PARTIAL },
}

export const Chief = {
    name: 'A chief',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('textbox', { name: 'Name' })[0]).toHaveValue('Strategic FC')
        await expect(canvas.getByText(/Code strategic · 4 holding it · Role Strategic FC/)).toBeVisible()
        await expect(canvas.queryByRole('checkbox')).toBeNull()
        // Renaming is the chief's; removing a rank with a Discord role isn't.
        await expect(canvas.getAllByRole('textbox', { name: 'Name' })[0]).not.toHaveAttribute('readonly')
        await expect(canvas.getByText('Has a Discord role: the People Team removes it.')).toBeVisible()
        const removes = canvas.getAllByRole('button', { name: 'Remove' })
        await expect(removes).toHaveLength(2)
        await expect(removes[0]).toHaveAttribute('data-confirm-content', '9 members holding it keep their membership without a rank, and lose its Discord role if it has one.')
        await expect(canvas.queryByRole('button', { name: 'Remove role' })).toBeNull()
        await expect(canvas.getByRole('button', { name: 'Add rank' })).toBeVisible()
    },
}

export const PeopleTeam = {
    name: 'The People Team',
    args: { data: { ...tribe_group_ranks, can_link_roles: true } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const unlink = canvas.getByRole('button', { name: 'Remove role' })
        await expect(unlink).toHaveAttribute('data-confirm-target', 'The Strategic FC Discord role')
        await expect(unlink).toHaveAttribute('data-confirm-content', '4 members holding this rank lose it. The rank stays.')
        await expect(canvas.getByRole('checkbox', { name: 'Give back Warzone FC' })).not.toBeChecked()
        // Skirmish and the new rank can be given a new role, under a name of their choosing.
        await expect(canvas.getAllByRole('checkbox', { name: 'Discord role' })).toHaveLength(2)
        await expect(canvas.getAllByRole('textbox', { name: 'Role name' })[0]).toHaveAttribute('placeholder', 'Fleet Commanders Skirmish FC')
        await expect(canvasElement.querySelectorAll('input[name="role_field"]')).toHaveLength(3)
    },
}

export const Empty = {
    args: { data: { ranks: [], can_link_roles: false } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No ranks yet')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Add rank' })).toBeVisible()
    },
}

export const SaveRefused = {
    name: 'A change the API refused',
    args: { status: { kind: 'error', message: 'The group already has a rank with code fc.' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('The group already has a rank with code fc.')
    },
}
