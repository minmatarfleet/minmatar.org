import { expect } from 'storybook/test'
import AffiliationTypeSection from '@components/blocks/AffiliationTypeSection.astro'
import { affiliation_type } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/AffiliationTypeSection',
    component: AffiliationTypeSection,
    parameters: {
        docs: {
            description: {
                component: "One affiliation type on `/alliance/affiliation-types/` (People Team): its corporations with **Take off**, a search to add any corporation, what else is on the type and recent changes. Every change opens a dialog that counts who it affects first.",
            },
        },
    },
    args: { data: affiliation_type, save_failed: false },
}

export const WithCorporations = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const html = canvasElement.innerHTML
        await expect(html).toContain('EXMPL · 42 registered pilots')
        await expect(html).toContain('Take Example Corp off Alliance?')
        await expect(html).toContain('Arkan Veld put Example Corp on Alliance')
        await expect(html).toContain('Someone took Test Corp off Alliance')
        await expect(html).toContain('Pilots by name: 3')
    },
}

export const Empty = {
    args: { data: { ...affiliation_type, corporations: [], history: [] } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const html = canvasElement.innerHTML
        await expect(html).toContain('No corporations listed')
        await expect(html).toContain('No changes yet')
    },
}

export const ChangeFailed = {
    args: { save_failed: true },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('[role="alert"]')?.textContent).toContain('save the change')
    },
}
