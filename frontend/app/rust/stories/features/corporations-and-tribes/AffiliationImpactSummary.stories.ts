import { expect } from 'storybook/test'
import AffiliationImpactSummary from '@components/blocks/AffiliationImpactSummary.astro'
import { affiliation_removal } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/AffiliationImpactSummary',
    component: AffiliationImpactSummary,
    parameters: {
        docs: {
            description: {
                component: "The confirm dialog on the affiliation types page: who moves where, who keeps the type and why, who gains or loses standing, and which trials and leaves end. Lines with nobody are left out.",
            },
        },
    },
    args: {
        impact: affiliation_removal,
        type_name: 'Alliance',
        action: 'remove',
        post_url: '/partials/affiliation_type_component/?affiliation_id=1',
        target: '#affiliation-type-1',
    },
}

export const TakingOff = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const text = canvasElement.textContent?.replace(/\s+/g, ' ') ?? ''
        await expect(text).toContain('Alliance → Associate 36')
        await expect(text).toContain('Keep Alliance (listed by name) 2')
        await expect(text).toContain('Lose Alliance standing, Discord roles and fleet access 40')
        await expect(text).toContain('Trials ending (become active) 3')
        await expect(text).not.toContain('Starting on trial')
        await expect(text).toContain('Take off Alliance')
    },
}

export const Adding = {
    args: {
        action: 'add',
        impact: { pilots: 12, moves: [{ from_type: null, to_type: 'Alliance', count: 12 }], keeps: [], trials_starting: 12, trials_ending: 0, leave_ending: 0 },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const text = canvasElement.textContent?.replace(/\s+/g, ' ') ?? ''
        await expect(text).toContain('Gain Alliance standing, Discord roles and fleet access 12')
        await expect(text).toContain('Starting on trial 12')
        await expect(text).toContain('Add to Alliance')
    },
}

export const NobodyChanges = {
    args: {
        impact: { pilots: 0, moves: [], keeps: [], trials_starting: 0, trials_ending: 0, leave_ending: 0 },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.textContent).toContain("No pilot's affiliation changes.")
    },
}
