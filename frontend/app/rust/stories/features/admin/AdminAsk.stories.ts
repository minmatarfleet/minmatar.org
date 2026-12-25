import { expect, userEvent, waitFor, within } from 'storybook/test'
import AdminAsk from '@components/blocks/admin/AdminAsk.astro'

type PlayArgs = { canvasElement: HTMLElement }

const asked = (link: HTMLElement) => new URL(link.getAttribute('href')!).searchParams.get('q')

export default {
    title: 'Features/Admin/AdminAsk',
    component: AdminAsk,
    parameters: {
        docs: {
            description: {
                component: '“Ask Claude” under an Admin screen’s title. The button opens a new Claude chat with the request typed in, and the person sends it there. A phone shows the button alone.',
            },
        },
    },
    argTypes: {
        subject: { control: 'text', description: 'What is open, as the request starts.' },
        example: { control: 'text', description: 'A request, shown as the field’s hint.' },
        connected: { control: 'boolean', description: 'Whether Claude is connected; if not, the button leads to /mcp/.' },
    },
    args: {
        subject: 'Freight',
        example: 'raise every Jita route by 50',
        connected: true,
    },
}

export const Connected = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        const link = canvas.getByRole('link')
        await expect(link).toHaveAttribute('target', '_blank')
        await expect(asked(link)).toBe('With Minmatar Fleet, change Freight: ')
        const field = canvasElement.querySelector('input')!
        await expect(field).toHaveAttribute('placeholder', 'Ask Claude: raise every Jita route by 50')
        await userEvent.type(field, 'Jita & Hek +50%')
        await waitFor(() => expect(asked(link)).toBe('With Minmatar Fleet, change Freight: Jita & Hek +50%'))
        await userEvent.clear(field)
    },
}

export const NotConnected = {
    args: { connected: false },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'Connect Claude' })).toHaveAttribute('href', '/mcp/')
        await expect(canvasElement.querySelector('input')).toBeDisabled()
    },
}

export const LongName = {
    args: { subject: 'Capitals / Carriers & Dreadnoughts, requirements', example: 'require Tactical Logistics Reconfiguration V and any one of the four force auxiliaries in Amamake' },
    play: async ({ canvasElement }: PlayArgs) => {
        const line = canvasElement.querySelector('.admin-ask')!
        await expect(line.scrollWidth).toBeLessThanOrEqual(line.clientWidth)
        await expect(asked(within(canvasElement).getByRole('link'))).toBe('With Minmatar Fleet, change Capitals / Carriers & Dreadnoughts, requirements: ')
    },
}
