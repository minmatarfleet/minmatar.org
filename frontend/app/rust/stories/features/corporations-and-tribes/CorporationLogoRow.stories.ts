import { expect, within } from 'storybook/test'
import CorporationLogoRow from '@components/blocks/CorporationLogoRow.astro'
import { logo_row_items } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/CorporationLogoRow',
    component: CorporationLogoRow,
    parameters: {
        docs: {
            description: {
                component: [
                    "Five corporations' logos with the open one in the middle. The row goes round, so the arrows reach every corporation. In the bottom bar of a corporation's page (`/alliance/corporations/<corp>/`, when opened from Our corporations) each logo links to that corporation, and the arrows at its ends to the ones before and after this one; under the slides (`/alliance/corporations/`, `controls`) each picks a slide.",
                    'Under the slides it needs an Alpine scope around it with `active` and `go(index)`.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        items: { control: 'object' },
        selected: { control: 'number', description: "The selected logo's index; -1 for none." },
        controls: { control: 'boolean', description: 'Drive the slides around it instead of linking to pages.' },
    },
    args: { items: logo_row_items, selected: 0 },
}

export const Links = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const links = within(canvasElement).getAllByRole('link').filter((link) => !link.hasAttribute('aria-label'))
        await expect(links).toHaveLength(5)
        await expect(links[2]).toHaveAttribute('aria-current', 'page')
        await expect(links[3]).not.toHaveAttribute('aria-current')
    },
}

export const NoneSelected = {
    args: { selected: -1 },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('[aria-current]')).toBeNull()
    },
}
