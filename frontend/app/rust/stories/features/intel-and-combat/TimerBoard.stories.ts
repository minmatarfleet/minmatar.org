import { expect, waitFor, within } from 'storybook/test'
import TimerBoard from '@components/blocks/TimerBoard.astro'
import { board_active, board_coming } from '../../../fixtures/features/intel-and-combat'

type Ctx = { canvasElement: HTMLElement }

const soon = (seconds: number) => new Date(Date.now() + seconds * 1000).toISOString()
const section = (canvas: HTMLElement, name: string | RegExp) => within(canvas).getByRole('region', { name })
const places = (element: HTMLElement) => [...element.querySelectorAll('.timer-row__place')].map((place) => place.textContent)

export default {
    title: 'Features/Intel and combat/TimerBoard',
    component: TimerBoard,
    parameters: {
        docs: {
            description: {
                component: [
                    'The structure timers of Universe > Timers and of a campaign\'s Timers tab: one row each, what is active on top, the rest by EVE day.',
                    'Active rows count down to the repair, or say Unknown when it is only our guess. With nothing active, the next timer is the one tall gold row. Rows move to Active now and leave by themselves.',
                    'Scenarios: active and coming, a quiet week, a timer coming out and one repairing while you look, and none.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        timers: { control: 'object', description: 'From GET /universe/timers or a campaign\'s timers.' },
        can_schedule: { control: 'boolean', description: 'Opened rows offer Schedule fleet.' },
    },
    args: { timers: [...board_coming, ...board_active], can_schedule: true },
}

export const ActiveNow = {
    play: async ({ canvasElement }: Ctx) => {
        const active = section(canvasElement, 'Active now')
        // Soonest to repair first, then the one whose repair is only our guess.
        await expect(places(active)).toEqual(['Amamake', 'Auga II', 'Auga'])
        await expect(active.querySelectorAll('.is-lit')).toHaveLength(3)
        await expect(canvasElement.querySelectorAll('.is-lit')).toHaveLength(3)
        await waitFor(() => expect(active.querySelector('[data-count]')).toHaveTextContent(/^\dm\d+s$/))
        // How long a customs office stays open isn't confirmed: no countdown.
        await expect(active.querySelector('#timer-803 [data-count]')).toHaveTextContent(/^Unknown$/)
    },
}

export const QuietWeek = {
    args: { timers: board_coming },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByRole('region', { name: 'Active now' })).toBeNull()
        const lit = [...canvasElement.querySelectorAll<HTMLElement>('.is-lit')]
        await expect(lit.map((row) => row.id)).toEqual(['timer-804'])
        await waitFor(() => expect(lit[0].querySelector('[data-count]')).toHaveTextContent(/^24h5\dm\d+s$/))
        const ours = canvasElement.querySelector<HTMLElement>('#timer-805')
        await expect(ours).toHaveTextContent('Defend · Old Forge · Athanor · Final timer')
        await expect(canvasElement.querySelector('#timer-806')).toHaveTextContent('Quiet Harbour · Fortizar · Armor timer')
        await expect(canvasElement.querySelector('#timer-806 [data-count]')).toHaveTextContent('3d1h')
    },
}

export const RowOpened = {
    play: async ({ canvasElement }: Ctx) => {
        const row = canvasElement.querySelector<HTMLDetailsElement>('#timer-804')!
        row.querySelector('summary')!.click()
        await waitFor(() => expect(row.open).toBe(true))
        const opened = within(row)
        await expect(opened.getByRole('link', { name: 'Schedule fleet' })).toHaveAttribute('href', expect.stringContaining('/fleets/add/?timer='))
        await expect(opened.getByRole('button', { name: 'Copy timer' })).toBeInTheDocument()
        await expect(opened.getByRole('link', { name: 'Autumn Campaign' })).toHaveAttribute('href', '/campaigns/autumn-campaign/')
        await waitFor(() => expect(row.querySelector('.timer-row__local')).toHaveTextContent('your time'))
    },
}

/** One comes out and one repairs while you look: no reload, and an open row stays open. */
export const WhileYouLook = {
    args: {
        timers: [
            { ...board_coming[1], id: 811, at: soon(2), repair_ends: soon(3600) },
            { ...board_active[0], id: 812, at: soon(-60), repair_ends: soon(2) },
            board_coming[0],
        ],
        can_schedule: false,
    },
    play: async ({ canvasElement }: Ctx) => {
        const coming = canvasElement.querySelector<HTMLDetailsElement>('#timer-811')!
        coming.open = true
        await waitFor(() => expect(canvasElement.querySelector('#timer-812')).toBeNull(), { timeout: 6000 })
        await waitFor(() => expect(section(canvasElement, 'Active now')).toContainElement(coming), { timeout: 6000 })
        await expect(coming).toHaveClass('is-lit')
        await expect(coming.open).toBe(true)
        await waitFor(() => expect(coming.querySelector('[data-count]')).toHaveTextContent(/^\d+m\d+s$/))
        await expect(within(canvasElement).queryByRole('link', { name: 'Schedule fleet' })).toBeNull()
    },
}

export const NoneComingUp = {
    args: { timers: [] },
    play: async ({ canvasElement }: Ctx) => {
        await waitFor(() => expect(within(canvasElement).getByText('No timers coming up')).toBeVisible())
        await expect(within(canvasElement).queryByRole('region')).toBeNull()
    },
}
