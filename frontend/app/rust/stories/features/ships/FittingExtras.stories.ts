import { expect, userEvent, within } from 'storybook/test'
import FittingExtras from '@components/blocks/FittingExtras.astro'
import type { PlayArgs } from './_helpers'
import { drones_seven, rifter_contents } from '../../../fixtures/features/ships'

const refits = [{ id: 5, name: '[FL33T] Large complexes', description: 'More tank', eft_format: '[Rifter, Large complexes]', base_fitting_id: 1, created_at: '', updated_at: '' }]

export default {
    title: 'Features/Ships/FittingExtras',
    component: FittingExtras,
    parameters: { docs: { description: { component: 'Closed rows under a fit’s ring: drones, cargo, pods, refits and the EFT text.' } } },
    argTypes: {
        drones: { control: 'object', description: 'The kinds of drone: four on the row, or three and how many more.' },
        groups: { control: 'object', description: 'Cargo and pods (`FittingGroup[]`), from `fitting_contents()`.' },
        refits: { control: 'object', description: 'The fit’s refits.' },
        eft: { control: 'text', description: 'The fit as EFT text.' },
    },
    args: { groups: rifter_contents.groups, refits, eft: '[Rifter, Brawler]\nGyrostabilizer II' },
}

export const Closed = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect([...canvasElement.querySelectorAll('summary')].map((row) => row.textContent?.replace(/\s+/g, ' ').trim())).toEqual(['Cargo hold2', 'Minimum pod1', 'Refits1', 'EFT'])
        await expect(view.getByText('Hail S')).not.toBeVisible()
        await userEvent.click(view.getByText('Refits'))
        await expect(view.getByText('Large complexes')).toBeVisible()
    },
}

export const OneRow = {
    name: 'A fit with only cargo',
    args: { groups: rifter_contents.groups.slice(0, 1), refits: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect([...canvasElement.querySelectorAll('summary > :first-child')].map((row) => row.textContent)).toEqual(['Cargo hold', 'EFT'])
    },
}

export const Drones = {
    name: 'Seven kinds of drone',
    args: { drones: drones_seven, groups: [], refits: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(canvasElement.querySelectorAll('.fitting-extras__drones img')).toHaveLength(3)
        await expect(view.getByText('+4')).toBeVisible()
        await expect(view.getByText('Berserker II')).not.toBeVisible()
        await userEvent.click(view.getByText('Drones'))
        await expect(view.getByText('Berserker II')).toBeVisible()
    },
}
