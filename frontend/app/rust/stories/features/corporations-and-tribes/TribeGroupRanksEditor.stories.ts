import { expect, within } from 'storybook/test'
import TribeGroupRanksEditor from '@components/blocks/TribeGroupRanksEditor.astro'
import { tribe_group_ranks } from '../../../fixtures/features/corporations-and-tribes'

const PARTIAL = '/partials/tribe_group_ranks_component/?tribe_id=3&group_id=7'

export default {
    title: 'Features/Corporations and tribes/TribeGroupRanksEditor',
    component: TribeGroupRanksEditor,
    parameters: {
        docs: {
            description: {
                component: 'A tribe group\'s ranks on its Chiefs tab, for its chiefs (#3001): name and order each rank, add one, remove one (asks first and says how many members hold it). Giving a rank its own Discord role is for the People Team (`can_link_roles`); chiefs see the role read-only. Each row is its own htmx form posting to `tribe_group_ranks_component`.',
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
        await expect(canvas.getByText(/Code strategic · 4 holding it · Role Fleet Commanders Strategic FC/)).toBeVisible()
        await expect(canvas.queryByRole('checkbox', { name: 'Discord role' })).toBeNull()
        const remove = canvas.getAllByRole('button', { name: 'Remove' })[1]
        await expect(remove).toHaveAttribute('data-confirm-content', '9 members holding it keep their membership without a rank, and lose its Discord role if it has one.')
        await expect(canvas.getByRole('button', { name: 'Add rank' })).toBeVisible()
    },
}

export const PeopleTeam = {
    name: 'The People Team',
    args: { data: { ...tribe_group_ranks, can_link_roles: true } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const boxes = canvas.getAllByRole('checkbox', { name: 'Discord role' })
        await expect(boxes).toHaveLength(3)
        await expect(boxes[0]).toBeChecked()
        await expect(boxes[1]).not.toBeChecked()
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
