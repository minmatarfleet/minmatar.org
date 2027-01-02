import { expect, within } from 'storybook/test'
import CorporationSilhouetteSlide from '@components/blocks/CorporationSilhouetteSlide.astro'
import { a_rat_showcase } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/CorporationSilhouetteSlide',
    component: CorporationSilhouetteSlide,
    parameters: {
        docs: {
            description: {
                component: 'The slide on `/alliance/corporations/` of a corporation that has no art yet: two silhouettes, its logo, name, one line (`tagline`, set by its CEO) with the timezones it lists, and introduction.',
            },
        },
    },
    argTypes: {
        corporation: { control: 'object' },
        mirror_slide: { control: 'boolean', description: 'Art on the right.' },
    },
    args: { corporation: a_rat_showcase },
}

export const Typical = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: a_rat_showcase.corporation_name })).toBeInTheDocument()
        await expect(canvas.getByText('Casual PvP')).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: 'Learn more', hidden: true })).toBeInTheDocument()
    },
}

export const NoTagline = {
    args: { corporation: { ...a_rat_showcase, tagline: '' }, mirror_slide: true },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('.tagline')?.textContent?.trim()).toBe('EU · US · AU')
    },
}

export const OnTrial = {
    args: { corporation: { ...a_rat_showcase, trial: true } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('.tagline')).toHaveTextContent('Casual PvP · On trial')
    },
}
