// Which cancelled fleets a pilot has seen (#4230). Fleet Schedule shows a
// cancelled fleet once, then hides it; what was seen is kept in this browser.
// Alpine source for FleetSchedule and the fleet's own page, which share the list.

const STORAGE_KEY = 'fleets.cancelled_seen'

interface CancellableFleet {
    id:             number;
    status?:        string | null;
    cancelled_at?:  string | null;
}

/** One cancellation of one fleet, so a fleet restored and cancelled again counts as new; empty when it isn't cancelled. */
export function cancelled_mark(fleet:CancellableFleet):string {
    return fleet.status === 'cancelled' ? `${fleet.id}@${fleet.cancelled_at ?? ''}` : ''
}

/** An expression for the marks seen in this browser. */
export const SEEN_MARKS = `(() => {
    try {
        const seen = JSON.parse(localStorage.getItem('${STORAGE_KEY}'))
        return Array.isArray(seen) ? seen : []
    } catch (e) { return [] }
})()`

/** An expression that saves `marks`, a JavaScript expression for the whole list. */
export const save_seen = (marks:string) =>
    `(() => { try { localStorage.setItem('${STORAGE_KEY}', JSON.stringify(${marks})) } catch (e) {} })()`

/** An expression that adds `mark`, a JavaScript expression for one mark. */
export const add_seen = (mark:string) => save_seen(`[...new Set([...${SEEN_MARKS}, ${mark}])]`)
