import { expect, within } from 'storybook/test'
import TribeGroupRequirementsEditor from '@components/blocks/TribeGroupRequirementsEditor.astro'
import {
    tribe_group_requirements,
    tribe_group_requirements_empty,
    tribe_group_requirements_inactive_staging,
    tribe_group_requirements_last,
} from '../../../fixtures/features/corporations-and-tribes'

const PARTIAL = '/partials/tribe_group_settings_component/?section=requirements&tribe_id=3&group_id=7'

export default {
    title: 'Features/Corporations and tribes/TribeGroupRequirementsEditor',
    component: TribeGroupRequirementsEditor,
    parameters: {
        docs: {
            description: {
                component: [
                    'A tribe group\'s qualification requirements on its Settings tab, for its chiefs (#3001). A pilot qualifies by meeting any one requirement; inside one, every skill at its level and any one of its ships (optionally at a staging location).',
                    'The editor is a plain htmx form: adding or removing a row posts it back and the partial `tribe_group_settings_component?section=requirements` renders it again (`helpers/tribe_group_requirements.ts`). Removing a requirement asks first and names the consequence.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        data: { control: 'object', description: 'GET /api/tribes/groups/{id}/requirements.' },
        partial_url: { control: 'text' },
        editing: { control: 'object', description: 'The requirement being edited, with type names for its rows; null shows the list.' },
        status: { control: 'object' },
    },
    args: { data: tribe_group_requirements, partial_url: PARTIAL },
}

export const List = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Option 1')).toBeVisible()
        // Skills and ships render as on the group page (TribalGroupRequirements).
        await expect(canvas.getByText('Minmatar Dreadnought IV')).toBeVisible()
        await expect(canvasElement.querySelector('[data-tippy-content="Naglfar Fleet Issue"]')).not.toBeNull()
        await expect(canvas.getByText('At staging: Naglfar: Amamake - Staging')).toBeVisible()
        const remove = canvas.getAllByRole('button', { name: 'Remove' })[0]
        await expect(remove).toHaveAttribute('data-confirm-title', 'Remove option 1?')
        // Requirements are checked live: current members can stop qualifying.
        await expect(remove).toHaveAttribute('data-confirm-content', 'Pilots who only meet this option stop qualifying. Current members may show as not qualifying.')
        await expect(remove.getAttribute('data-post-url')).toContain('op=delete')
        await expect(remove.getAttribute('data-post-url')).toContain('requirement=11')
        await expect(canvas.getByRole('button', { name: 'Add requirement' })).toBeVisible()
    },
}

export const LastRequirement = {
    args: { data: tribe_group_requirements_last },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const remove = canvas.getAllByRole('button', { name: 'Remove' })[0]
        // Removing the last one opens the group: the dialog says so.
        await expect(remove).toHaveAttribute('data-confirm-content', 'This is the last requirement. Without it, any eligible pilot can join.')
    },
}

export const Empty = {
    args: { data: tribe_group_requirements_empty },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No requirements: any eligible pilot can apply')).toBeVisible()
        await expect(canvas.queryByText('Option 1')).toBeNull()
    },
}

export const Editing = {
    args: {
        editing: {
            id: 11,
            draft: {
                skills: [{ type_id: 20525, level: 4 }],
                ships: [{ type_id: 19722, location_ids: [1022167642188] }],
            },
            names: { 20525: 'Minmatar Dreadnought', 19722: 'Naglfar' },
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Save requirement' })).toHaveAttribute('value', 'save')
        await expect(canvas.getByRole('button', { name: 'Add skill' })).toHaveAttribute('value', 'add_skill')
        await expect(canvas.getAllByRole('button', { name: 'Remove' })[0]).toHaveAttribute('value', 'remove_skill:0')
        await expect(canvasElement.querySelector('input[name="skill_type_0"]')).toHaveValue('20525')
        await expect(canvasElement.querySelector('select[name="skill_level_0"] option[selected]')).toHaveTextContent('IV')
        await expect(canvas.getByRole('checkbox', { name: 'Amamake - Staging' })).toBeChecked()
        await expect(canvas.getByRole('checkbox', { name: 'Huola - Forward' })).not.toBeChecked()
        await expect(canvasElement.querySelector('input[name="skill_rows"]')).toHaveValue('1')
    },
}

export const InactiveStaging = {
    name: 'A ship that names an inactive staging',
    args: {
        data: tribe_group_requirements_inactive_staging,
        editing: {
            id: 11,
            draft: {
                skills: [{ type_id: 20525, level: 4 }],
                ships: [
                    { type_id: 19722, location_ids: [1022167642188, 1022734985679] },
                    { type_id: 73790, location_ids: [] },
                ],
            },
            names: { 20525: 'Minmatar Dreadnought', 19722: 'Naglfar', 73790: 'Naglfar Fleet Issue' },
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        // Named, ticked and removable on the ship that has it; not offered to the other ship.
        const inactive = canvas.getAllByRole('checkbox', { name: 'Old Hek - Staging (no longer a staging)' })
        await expect(inactive).toHaveLength(1)
        await expect(inactive[0]).toBeChecked()
        await expect(inactive[0]).toHaveAttribute('name', 'ship_loc_0')
        await expect(canvas.queryByText(/1022734985679/)).toBeNull()
    },
}

export const InactiveStagingList = {
    name: 'The list names an inactive staging',
    args: { data: tribe_group_requirements_inactive_staging },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/Old Hek - Staging/)).toBeVisible()
        await expect(canvas.queryByText(/1022734985679/)).toBeNull()
        // One "Requirements" heading, not a second title on the group under it.
        await expect(canvas.getAllByText('Requirements', { exact: true })).toHaveLength(1)
    },
}

export const SaveRefused = {
    name: 'A save the API refused',
    args: {
        editing: { id: null, draft: { skills: [{ type_id: null, level: 5 }], ships: [] }, names: {} },
        status: { kind: 'error', message: 'Add at least one skill or ship.' },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Add at least one skill or ship.')
    },
}
