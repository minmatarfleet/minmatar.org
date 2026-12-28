import { expect, userEvent, waitFor, within } from 'storybook/test'
import FittingRing from '@components/blocks/FittingRing.astro'
import type { PlayArgs } from './_helpers'
import { azariel_slots, drones_seven, fit_check_fits, fit_check_over, rifter_contents } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingRing',
    component: FittingRing,
    parameters: { docs: { description: { component: 'A fit as the game shows it: its slots in a ring around the ship, drones on the inner left, and power grid and CPU in use on the inner lower right. The icons shrink until every slot fits, so none overlap. Pointing at a module names it; on a phone a tap picks the nearest one and opens a drawer. Modules to swap for this pilot have a gold outline. Slots come from `fitting_contents()`, positions from `ring_layout()`.' } } },
    argTypes: {
        ship_id: { control: 'number', description: 'The hull. Its cut-out picture is in `public/images/ships/cutouts/`; without one it shows the ordinary render, faded.' },
        ship_name: { control: 'text', description: 'The picture’s alternative text.' },
        ring: { control: 'object', description: 'Every slot, empty ones included (`RingSlot[]`).' },
        drones: { control: 'object', description: 'The kinds of drone: four, or three and how many more.' },
        check: { control: 'object', description: 'What the fit takes for this pilot (`FittingCheck`), or null for a ring without bars.' },
        oob: { control: 'boolean', description: 'Sent again out of band, after picking another character.' },
    },
    args: { ship_id: 587, ship_name: 'Rifter', ring: rifter_contents.slots, drones: drones_seven.slice(0, 3), check: fit_check_fits },
}

const boxes = (canvas: HTMLElement) => [...canvas.querySelectorAll('.fitting-ring__slot:not(.fitting-ring__slot--drone)')].map((slot) => slot.getBoundingClientRect())
const overlaps = (all: DOMRect[]) => all.flatMap((a, i) => all.slice(i + 1).filter((b) =>
    Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0.5 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5))

export const Fits = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByRole('button', { name: /^Damage Control II, Low slot, 30 CPU, 1 PG$/ })).toBeVisible()
        await expect(view.getByRole('button', { name: /Republic Fleet.*offline$/ })).toBeVisible()
        await expect(canvasElement.querySelectorAll('.fitting-ring__slot--empty')).toHaveLength(2)
        await expect(canvasElement.querySelector('.fitting-ring__numbers')?.textContent?.replace(/\s+/g, ' ')).toContain('340 / 350')
        await userEvent.hover(view.getByRole('button', { name: /^Warp Scrambler II/ }))
        if (window.innerWidth > 960) await waitFor(() => expect(canvasElement.querySelector('.fitting-ring__name')).toHaveTextContent('Warp Scrambler II'))
    },
}

export const Over = {
    name: 'Over on CPU, two swaps away',
    args: { check: fit_check_over },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(canvasElement.querySelector('.fitting-ring__bar--cpu')).toHaveClass('is-over')
        await expect(canvasElement.querySelector('.fitting-ring__bar--power')).not.toHaveClass('is-over')
        // Both Gyrostabilizers and the Damage Control.
        await expect(canvasElement.querySelectorAll('.fitting-ring__slot--swap')).toHaveLength(3)
    },
}

export const MostSlots = {
    name: '25 slots and seven kinds of drone',
    args: { ship_id: 85087, ship_name: 'Azariel', ring: azariel_slots, drones: drones_seven, check: { ...fit_check_fits, power_used: 2_850_000, power_output: 3_000_000 } },
    play: async ({ canvasElement }: PlayArgs) => {
        const all = boxes(canvasElement)
        await expect(all).toHaveLength(25)
        await expect(overlaps(all)).toHaveLength(0)
        await expect(canvasElement.querySelector('.fitting-ring__numbers')).toHaveTextContent('2,850k / 3,000k')
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'All 7 kinds of drone' }))
        await waitFor(() => expect(within(canvasElement).getByText('Berserker II')).toBeVisible())
    },
}

export const Unchecked = {
    name: 'Not checked',
    args: { check: null, drones: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(canvasElement.querySelector('.fitting-ring__bar')).toBeNull()
        await expect(canvasElement.querySelector('.fitting-ring__numbers')).toBeNull()
    },
}
