import { expect, within } from 'storybook/test'
import CampaignStructuresTable from '@components/blocks/CampaignStructuresTable.astro'
import {
    structures_busy,
    structures_edge,
    structures_single,
    structures_typical,
} from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignStructuresTable',
    component: CampaignStructuresTable,
    parameters: {
        docs: {
            description: {
                component: [
                    'The structures under recon in a campaign\'s theatre, on `/campaigns/<slug>/` (Structures tab): search, Status / Owner / System filters, chips for a known reinforcement hour and a recorded fitting, sortable columns and pages of 15 (`campaign_table` over the rendered rows). Systems link to DOTLAN, owners to zKillboard with their logo, and each row\'s Actions menu opens its details or its fitting in the site modal. Managers get one Add structure button; timers live on the Timers tab.',
                    'Scenarios: a typical mix of friendly, hostile and destroyed structures, a single reinforced keep, a busy 14-row list, the empty state, a manager\'s Add structure button, and long names with unknown structure types.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        structures: { control: 'object', description: 'Structures from `/api/campaigns/<slug>`.' },
        slug: { control: 'text', description: 'Campaign slug the report and timer dialogs preselect.' },
        show_add_timer: { control: 'boolean', description: 'Show the Add structure button (managers).' },
        parties: { control: 'object', description: 'The campaign\'s sides: owners recorded by name link and show logos through them.' },
        tracking: { control: 'text', description: 'Optional summary line under the hint, e.g. "3 destroyed · 7 remaining".' },
    },
    args: { structures: structures_typical, slug: 'snuffed-out-sovereignty', show_add_timer: false, tracking: '' },
}

export const Typical = {
    args: { tracking: '1 destroyed · 4 remaining' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Structures' })).toBeVisible()
        await expect(canvas.getAllByRole('row')).toHaveLength(structures_typical.length + 1)
        // Each row's Actions menu is named after the structure.
        await expect(canvas.getByRole('button', { name: /Actions for Amamake - Freeport/ })).toBeVisible()
        await expect(canvas.getByText('1 destroyed · 4 remaining')).toBeVisible()
        // Statuses and owners also appear in the filter selects, so look for at least one.
        await expect(canvas.getAllByText('Reinforced').length).toBeGreaterThan(0)
        await expect(canvas.getByText('Destroyed')).toBeVisible()
        await expect(canvas.getByText('Unanchored')).toBeVisible()
        // Owner shows the owning alliance's ticker.
        await expect(canvas.getAllByText('MINMATAR').length).toBeGreaterThan(0)
        await expect(canvas.getAllByText('SNUFF').length).toBeGreaterThan(0)
        await expect(canvas.getByText('18:00')).toBeVisible()
        // The toolbar: search, the three filters and the quick-filter chips.
        await expect(canvas.getByRole('searchbox', { name: 'Search structures' })).toBeVisible()
        await expect(canvas.getByRole('combobox', { name: 'Status' })).toBeVisible()
        await expect(canvas.getByRole('combobox', { name: 'Owner' })).toBeVisible()
        await expect(canvas.getByRole('combobox', { name: 'System' })).toBeVisible()
        await expect(canvas.getByText('Fitting recorded')).toBeVisible()
        // Timers live on the Timers tab: no Next timer column, no Add timer button.
        await expect(canvas.queryByText('Next timer')).toBeNull()
        await expect(canvas.queryByRole('button', { name: 'Add timer' })).toBeNull()
    },
}

export const WithIntelButtons = {
    args: { show_add_timer: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        // Managers get one action: Add structure (the shared report dialog, tied to this campaign).
        await expect(canvas.getByRole('button', { name: 'Add structure' })).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Add timer' })).toBeNull()
        await expect(canvas.queryByRole('button', { name: 'Report structure' })).toBeNull()
    },
}

export const SingleReinforced = {
    args: { structures: structures_single },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('row')).toHaveLength(2)
        await expect(canvas.getByRole('button', { name: /Actions for Auga - Forward Keep/ })).toBeVisible()
        await expect(canvas.getAllByText('Reinforced').length).toBeGreaterThan(0)
        await expect(canvas.getAllByText('SNUFF').length).toBeGreaterThan(0)
    },
}

export const Busy = {
    args: { structures: structures_busy, show_add_timer: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('row')).toHaveLength(15)
        await expect(canvas.getByRole('button', { name: /Actions for Amamake - Citadel 1$/ })).toBeVisible()
        await expect(canvas.getByRole('button', { name: /Actions for Auga - Citadel 2$/ })).toBeVisible()
    },
}

export const Empty = {
    args: { structures: [], show_add_timer: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No structures under recon yet.')).toBeVisible()
        await expect(canvas.queryByRole('table')).toBeNull()
        // The button stays so a manager can add the first one.
        await expect(canvas.getByRole('button', { name: 'Add structure' })).toBeVisible()
    },
}

export const EdgeCases = {
    args: { structures: structures_edge },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('row')).toHaveLength(3)
        await expect(canvas.getByRole('button', { name: /A Structure With An Extraordinarily Long Name/ })).toBeVisible()
        // A reinforcement hour of 0 is a real value, not "no hour".
        await expect(canvas.getByText('00:00')).toBeVisible()
        // Every row, odd names included, gets its own Actions menu.
        await expect(canvas.getAllByRole('button', { name: /^Actions for / })).toHaveLength(2)
    },
}
