import { expect, within } from 'storybook/test'
import DoctrineGap from '@components/blocks/DoctrineGap.astro'
import type { PlayArgs } from './_helpers'
import { hurricane_fitting, scimitar_fitting } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/DoctrineGap',
    component: DoctrineGap,
    parameters: {
        docs: {
            description: {
                component: 'What keeps a pilot from being ready for a doctrine, above its ships: one sentence and the one button that fixes it. Not drawn when they are ready. The scenarios show ships in another system, no ship, and missing skills.',
            },
        },
    },
    argTypes: {
        notice: { control: 'object', description: 'The sentence, ships and button (`DoctrineGapNotice`, from `doctrine_gap_notice`).' },
    },
}

export const Elsewhere = {
    args: {
        notice: {
            text: 'Your Hurricane and Scimitar are in Huola, not Amamake.',
            ship_ids: [hurricane_fitting.ship_id, scimitar_fitting.ship_id],
            link: { label: 'Send by freight', href: '/market/freight/calculator/?to=60003760' },
        },
    },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Send by freight' }).getAttribute('href')).toContain('to=60003760')
        await expect(canvasElement.querySelectorAll('img')).toHaveLength(2)
    },
}

export const NoShip = {
    args: {
        notice: {
            text: 'You have no ship for this doctrine. It’s available on contracts.',
            ship_ids: [hurricane_fitting.ship_id],
            link: { label: 'See contracts', href: '/market/ops/contracts/' },
        },
    },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getAllByRole('link')).toHaveLength(1)
    },
}

export const Skills = {
    args: {
        notice: {
            text: 'Your Hurricane is closest, with 12 days of training left.',
            ship_ids: [hurricane_fitting.ship_id],
            train: { fitting_id: hurricane_fitting.id, fitting_name: hurricane_fitting.fitting_name },
        },
    },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('link', { name: 'View skill plan' })).toBeVisible()
    },
}
