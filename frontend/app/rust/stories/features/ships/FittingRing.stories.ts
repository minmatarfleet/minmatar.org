import { expect, userEvent, waitFor, within } from 'storybook/test'
import FittingRing from '@components/blocks/FittingRing.astro'
import type { PlayArgs } from './_helpers'
import { azariel_slots, fit_check_fits, fit_check_over, rifter_contents } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingRing',
    component: FittingRing,
    parameters: { docs: { description: { component: 'A fit as the game shows it: its slots in a ring around the ship (FittingShipModel: a picture, or on large screens a 3D model), each a piece of the ring, with power grid and CPU in use under it. The icons shrink until every slot fits, so none overlap. Pointing at a module names it; on a phone a tap picks the nearest one and opens a drawer. Modules to swap for this pilot have a gold outline. Slots come from `fitting_contents()`, positions from `ring_layout()`.' } } },
    argTypes: {
        ship_id: { control: 'number', description: 'The hull. Its cut-out picture is in `public/images/ships/cutouts/`; without one it shows the ordinary render, faded.' },
        ship_name: { control: 'text', description: 'The picture’s alternative text.' },
        ring: { control: 'object', description: 'Every slot, empty ones included (`RingSlot[]`).' },
        check: { control: 'object', description: 'What the fit takes for this pilot (`FittingCheck`), or null for a ring without bars.' },
        oob: { control: 'boolean', description: 'Sent again out of band, after picking another character.' },
    },
    args: { ship_id: 587, ship_name: 'Rifter', ring: rifter_contents.slots, check: fit_check_fits },
}

// Tilted icons have wide bounding boxes, so ask what a pointer finds in the middle of each.
const covered = (slots: Element[]) => slots.filter((slot) => {
    slot.scrollIntoView({ block: 'center', behavior: 'instant' })
    const { left, top, width, height } = slot.getBoundingClientRect()
    // The unit tests render this without a layout: nothing has a size there.
    return width > 0 && document.elementFromPoint(left + width / 2, top + height / 2)?.closest('.fitting-ring__slot') !== slot
})

export const Fits = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByRole('button', { name: /^Damage Control II, Low slot, 30 CPU, 1 PG$/ })).toBeVisible()
        await expect(view.getByRole('button', { name: /Republic Fleet.*offline$/ })).toBeVisible()
        await expect(canvasElement.querySelectorAll('.fitting-ring__piece--empty')).toHaveLength(2)
        await expect(canvasElement.querySelector('.fitting-ring__numbers')?.textContent?.replace(/\s+/g, ' ')).toContain('340 / 350')
        await userEvent.hover(view.getByRole('button', { name: /^Warp Scrambler II/ }))
        if (window.innerWidth > 960) await waitFor(() => expect(canvasElement.querySelector('.fitting-ring__name')).toHaveTextContent('Warp Scrambler II'))
    },
}

export const Over = {
    name: 'Over on CPU, two swaps away',
    args: { check: fit_check_over },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(canvasElement.querySelector('.fitting-ring__number--cpu')).toHaveClass('is-over')
        await expect(canvasElement.querySelector('.fitting-ring__number--power')).not.toHaveClass('is-over')
        // Both Gyrostabilizers and the Damage Control.
        await expect(canvasElement.querySelectorAll('.fitting-ring__piece--swap')).toHaveLength(3)
    },
}

export const MostSlots = {
    name: '25 slots',
    args: { ship_id: 85087, ship_name: 'Azariel', ring: azariel_slots, check: { ...fit_check_fits, power_used: 2_850_000, power_output: 3_000_000 } },
    play: async ({ canvasElement }: PlayArgs) => {
        const all = [...canvasElement.querySelectorAll('.fitting-ring__slot')]
        await expect(all).toHaveLength(canvasElement.querySelectorAll('.fitting-ring__piece:not(.fitting-ring__piece--empty)').length)
        await expect(canvasElement.querySelectorAll('.fitting-ring__piece')).toHaveLength(25)
        await waitFor(() => expect(covered(all)).toHaveLength(0))
        await expect(canvasElement.querySelector('.fitting-ring__numbers')).toHaveTextContent('2,850k / 3,000k')
    },
}

export const Unchecked = {
    name: 'Not checked',
    args: { check: null },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(canvasElement.querySelector('.fitting-ring__numbers')).toBeNull()
    },
}
