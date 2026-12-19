import { expect, within } from 'storybook/test'
import OrderFitting from '@components/blocks/OrderFitting.astro'
import { order_fitting_full, order_fitting_modules_only } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/OrderFitting',
    component: OrderFitting,
    parameters: {
        docs: {
            description: {
                component: [
                    'The fitting of an industry order line with "Fitting included" ticked (#3557), shown under the line on the order breakdown, in the claim dialog and on the delivery contract page. The line\'s item stays the hull; this block tells the builder the fitting is part of the delivery, gives the fitting\'s m3 for the ships in question (hull not counted), a button to copy the EFT and, for members who can create fitting orders, a button that fills in a Jita fitting buy order for them to review and place.',
                    'The contents are grouped as modules, drones and cargo; a charge loaded in a module is listed as cargo. Scenarios show a full fitting for several ships, the claim dialog\'s open contents, and a fitting with modules only.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        id: { control: 'text', description: 'Unique per page; the copy button reads the EFT from this id.' },
        hull_name: { control: 'text', description: 'The line\'s hull.' },
        fitting: { control: 'object', description: '`OrderFitting`: name, EFT, m3 per ship and contents.' },
        hulls: { control: 'number', description: 'Ships the m3 and the Jita order are for; left out, the m3 is per ship.' },
        open: { control: 'boolean', description: 'Show the contents on render.' },
        jita_order: { control: 'boolean', description: 'Offer the Jita fitting order (off inside another form).' },
    },
    args: { id: 'order-fitting-story', hull_name: 'Rifter', fitting: order_fitting_full, hulls: 4 },
}

export const FullFittingForFourShips = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Fitting included')).toBeInTheDocument()
        await expect(canvas.getByText(/The fitting is part of the delivery/)).toBeInTheDocument()
        await expect(canvas.getByText('Fitting: 210 m³ for 4 ships (hull not counted)')).toBeInTheDocument()
        await expect(canvas.getByText('Cargo (loaded charges included)')).toBeInTheDocument()
        await expect(canvas.getByText('Hobgoblin II')).toBeInTheDocument()
    },
}

export const InTheClaimDialog = {
    args: { hulls: null, open: true, jita_order: false },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Fitting: 52.5 m³ per ship (hull not counted)')).toBeInTheDocument()
        await expect(canvas.getByText('Barrage S')).toBeVisible()
        await expect(canvas.queryByText('Review a Jita fitting order')).toBeNull()
    },
}

export const ModulesOnly = {
    args: { fitting: order_fitting_modules_only, hulls: 1 },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Damage Control II')).toBeInTheDocument()
        await expect(canvas.queryByText('Drones')).toBeNull()
        await expect(canvas.queryByText(/^Cargo/)).toBeNull()
    },
}
