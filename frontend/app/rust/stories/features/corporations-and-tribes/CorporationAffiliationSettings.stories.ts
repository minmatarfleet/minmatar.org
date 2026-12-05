import { expect, within } from 'storybook/test'
import CorporationAffiliationSettings from '@components/blocks/CorporationAffiliationSettings.astro'
import {
    corporation_affiliations,
    corporation_affiliations_new,
} from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/CorporationAffiliationSettings',
    component: CorporationAffiliationSettings,
    parameters: {
        docs: {
            description: {
                component: [
                    'The Affiliation section of a corporation\'s Settings tab, for the People Team (#3004, `docs/auth/authorization.md`, "Setting a corporation\'s affiliation").',
                    'It names the affiliation type the corporation\'s pilots get, lists every type (highest priority first) with how the corporation matches it, and puts the corporation on a type\'s list or takes it off behind the site confirm dialog, which names the consequence. Generated corporation groups are read-only; the history shows the last 20 changes. The partial `corporation_affiliations_component` fetches and posts; the block only renders.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        data: { control: 'object', description: 'The API payload (GET corporations/{id}/affiliations).' },
        partial_url: { control: 'text' },
        save_failed: { control: 'boolean', description: 'The last change failed.' },
    },
    args: {
        data: corporation_affiliations,
        partial_url: '/partials/corporation_affiliations_component/?corporation_id=98000001',
    },
}

export const Listed = {
    name: 'On the Associate list',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Affiliation' })).toBeVisible()
        await expect(canvas.getByText(/^Its pilots get/)).toHaveTextContent('Its pilots get Associate.')
        await expect(canvas.getByText('On the list')).toBeVisible()
        await expect(canvas.getByText('Everyone gets it')).toBeVisible()
        const remove = canvas.getByRole('button', { name: 'Take off list' })
        await expect(remove).toHaveAttribute('data-confirm-content', 'Example Corp leaves the Associate list. Its pilots lose Associate unless their alliance or faction gives it.')
        await expect(remove.getAttribute('data-post-url')).toContain('action=remove')
        await expect(remove.getAttribute('data-post-url')).toContain('affiliation_id=2')
        await expect(canvas.getAllByRole('button', { name: 'Put on list' })).toHaveLength(3)
        await expect(canvas.getByText('Corp EXMPL Director')).toBeVisible()
        await expect(canvas.getByText('Arkan Veld', { exact: false })).toBeVisible()
        await expect(canvas.getByText('Someone', { exact: false })).toBeVisible()
    },
}

export const NotListed = {
    name: 'New corporation, nothing set',
    args: { data: corporation_affiliations_new },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/^Its pilots get/)).toHaveTextContent('Its pilots get Guest.')
        await expect(canvas.queryByRole('button', { name: 'Take off list' })).toBeNull()
        const add = canvas.getAllByRole('button', { name: 'Put on list' })[1]
        await expect(add).toHaveAttribute('data-confirm-title', 'Put on Associate?')
        await expect(canvas.getByText('Group generation is off for this corporation.')).toBeVisible()
        await expect(canvas.getByText('No groups yet')).toBeVisible()
        await expect(canvas.getByText('No changes yet')).toBeVisible()
    },
}

export const SaveFailed = {
    name: 'A change failed',
    args: { save_failed: true },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent("Couldn't save the change. Try again.")
    },
}

export const NamesEscaped = {
    name: 'Names are escaped in the confirm dialog',
    args: { data: { ...corporation_affiliations, name: '<b>Bold & Co</b>' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        // The dialog renders its content as HTML, so the name must arrive escaped.
        const remove = canvas.getByRole('button', { name: 'Take off list' })
        await expect(remove.getAttribute('data-confirm-content')).toContain('&lt;b&gt;Bold &amp; Co&lt;/b&gt; leaves the Associate list.')
    },
}
