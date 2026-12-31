import { expect, waitFor, within } from 'storybook/test'
import LocalTime from '@components/blocks/LocalTime.astro'
import { select_control } from '../../_controls'

type Play = { canvasElement: HTMLElement }

export default {
    title: 'Components/Feedback/LocalTime',
    component: LocalTime,
    parameters: {
        docs: {
            description: {
                component: [
                    'Shows an EVE (UTC) time in the viewer\'s own timezone, in one colour at every hour: "14:00 your time". The hour word ("Daytime", "Sleeptime") is the tippy tooltip.',
                    '`datetime` is the day and the clock ("Thu 24 Dec, 14:00"); `time` is the clock, with the weekday when the local day differs from the EVE day ("Thu 20:30"). Only the browser knows the zone, so Alpine writes it and the server sends a placeholder.',
                    'Pair it with the EVE time, as fleet cards do. Set `show_unit={false}` only where a label beside it already says whose time it is.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        eve_time: { control: 'date', description: 'The time in UTC, as a Date or an ISO string.' },
        format: select_control(['datetime', 'time'] as const, '`datetime` day and clock; `time` the clock (plus the weekday on a different local day).'),
        show_unit: { control: 'boolean', description: 'Write "your time" after it.' },
    },
    args: {
        eve_time: new Date('2026-11-21T19:00:00Z'),
        format: 'time',
        show_unit: true,
    },
}

export const Default = {
    play: async ({ canvasElement }: Play) => {
        await waitFor(() => expect(canvasElement.querySelector('.local-time')).toHaveTextContent(/^\s*(\w{3} )?\d{2}:\d{2} your time\s*$/))
    },
}

export const DateAndTime = {
    args: { format: 'datetime' },
    play: async ({ canvasElement }: Play) => {
        // "Sat 21 Nov, 19:00", or "21 Nov 2026, 19:00" from another year.
        await waitFor(() => expect(canvasElement.querySelector('.local-time')).toHaveTextContent(/^\s*(\w{3} \d+ \w{3}|\d+ \w{3} \d{4}), \d{2}:\d{2} your time\s*$/))
    },
}

export const WithoutUnit = {
    args: { show_unit: false },
    play: async ({ canvasElement }: Play) => {
        await waitFor(() => expect(canvasElement.querySelector('.local-time')).toHaveTextContent(/\d{2}:\d{2}\s*$/))
        await expect(within(canvasElement).queryByText(/your time/)).toBeNull()
    },
}

export const NoTime = {
    args: { eve_time: '' },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('—')).toBeVisible()
    },
}
