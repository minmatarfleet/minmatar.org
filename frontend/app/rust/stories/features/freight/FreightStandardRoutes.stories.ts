import { expect, screen, userEvent, waitFor, within } from 'storybook/test'
import FreightStandardRoutes from '@components/blocks/freight/FreightStandardRoutes.astro'
import { standard_routes } from '../../../fixtures/features/freight'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Freight/FreightStandardRoutes',
    component: FreightStandardRoutes,
    parameters: {
        docs: {
            description: {
                component: [
                    '"Choose a standard route for increased savings", under the checkout\'s Route: the standard routes leaving the From system or reaching the To system (`GET /api/freight/standard-routes`), grouped "From {system}" and "Into {system}" with the price per m³. Picking one loads `/partials/freight_route_component`, which fills From and To and re-quotes.',
                    'The quote partial renders it out of band, empty once the haul is on a standard route or is alliance logistics. On a phone it is one row, "Save with a standard route", that opens the list in a dialog.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        routes: { control: 'object', description: '`FreightStandardRoute[]`, "from" group first.' },
    },
    args: { routes: standard_routes },
}

export const Routes = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Choose a standard route for increased savings')).toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'Pick a standard route…' }))
        const [from] = await screen.findAllByRole('group', { name: 'From Jita' })
        await waitFor(() => expect(from).toBeVisible())
        await expect(within(from).getAllByRole('button')).toHaveLength(3)
        const into = screen.getAllByRole('group', { name: 'Into Huola' })[0]
        const amamake = within(into).getByRole('button', { name: /Amamake/ })
        await expect(amamake).toHaveTextContent('150')
        await expect(amamake.getAttribute('hx-get')).toContain('from_location=1022167642188')
        await expect(amamake).toHaveAttribute('hx-target', '#freight-route-ends')
    },
}

export const NoneNear = {
    args: { routes: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByText('Choose a standard route for increased savings')).toBeNull()
        await expect(canvasElement.querySelector('#freight-standard-routes')).toBeInTheDocument()
    },
}
