import { format_isk } from '@helpers/numbers'

/** ISK for campaign retrospectives: 1.25T ISK, 12M ISK. */
export function formatIsk(isk: number): string {
    return format_isk(isk)
}

/** "1 fleet", "1,204 fleets". */
export function fleets_label(count: number): string {
    return `${count.toLocaleString()} ${count === 1 ? 'fleet' : 'fleets'}`
}
