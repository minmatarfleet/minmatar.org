// Admin's list, as a market chief and as a CEO with nothing else see it.
import type { AdminListRow } from '@components/blocks/admin/AdminList.astro'
import { get_corporation_logo } from '@helpers/eve_image'
import type { ManageAssistantAction, ManageChange, ManageRequest, ManageRequestRow } from '@dtypes/api.minmatar.org'
import type { AdminNavArea } from '@helpers/admin'
import type { AdminFoundGroup } from '@helpers/admin_find'

const entry = (id: string, label: string, active = false) => ({ id, label, href: `#${id}`, active })

export const admin_areas: AdminNavArea[] = [
    { id: 'tribes', label: 'Tribes', icon: 'tribes', href: '#tribes', active: false, entries: [] },
    {
        id: 'market', label: 'Market', icon: 'market', active: true,
        entries: [entry('freight', 'Freight', true), entry('buyback', 'Buyback'), entry('hubs', 'Trade hubs')],
    },
    { id: 'content', label: 'Content', icon: 'content', active: false, entries: [entry('approvals', 'Publishing')] },
]

export const own_corporation: AdminNavArea[] = [
    {
        id: 'corporation', label: 'Rattini Tribe', icon: 'corporations', corporation_id: 98726134, active: true,
        entries: [entry('page', 'About page'), entry('requirements', 'Requirements', true)],
    },
]

export const admin_campaigns: AdminListRow[] = [
    { href: '#amamake', label: 'Amamake Push', detail: 'Active' },
    { href: '#winter', label: 'Winter Deployment', detail: 'Draft' },
]

export const admin_corporations: AdminListRow[] = [
    { href: '#rattini', label: 'Rattini Tribe', image: get_corporation_logo(98726134, 64) },
    { href: '#academy', label: 'Minmatar Fleet Academy', image: get_corporation_logo(98741376, 64) },
]

const change = (id: number, created_at: string, title: string, label: string, old_value: unknown, new_value: unknown, extra: Partial<ManageChange> = {}): ManageChange => ({
    id, created_at, title, screen: 'freight_routes', summary: title, action: 'changed',
    changes: [{ field: 'field', label, old: old_value, new: new_value, old_text: null, new_text: null }],
    user_name: 'Sif Karsk', character_id: 2112625428, can_undo: true, undone: false, assistant: 'Claude', approved_by: 'Arda Vell',
    ...extra,
})

export const admin_changes: ManageChange[] = [
    change(9, '2026-03-14T14:36:00Z', 'SRP, Guardian', 'amount', 200000000, 220000000),
    change(8, '2026-03-14T09:12:00Z', 'Freight', 'days to accept', 3, 7, { undone: true, can_undo: false, user_name: 'Runa Vell' }),
    change(7, '2026-03-12T22:05:00Z', 'Buyback', 'surplus', 60, 70, {
        changes: [
            { field: 'surplus', label: 'surplus', old: 60, new: 70, old_text: null, new_text: null },
            { field: 'enabled', label: 'open', old: false, new: true, old_text: null, new_text: null },
        ],
    }),
    change(6, '2026-03-12T19:02:00Z', '', '', null, null, {
        summary: 'Dreads: Tovi Karsk made a chief', action: '', changes: [], can_undo: false, user_name: 'Edda Vell',
    }),
]

export const admin_found: AdminFoundGroup[] = [
    {
        id: 'freight_routes', label: 'Freight', href: '#freight',
        rows: [
            { label: 'Jita ⇄ Rens', href: '#rens', value: '300 / 350', unit: 'ISK per m³' },
            { label: 'Jita → Amarr', href: '#amarr', value: '200', unit: 'ISK per m³' },
        ],
    },
    { id: 'buyback', label: 'Buyback', href: '#buyback', rows: [{ label: 'In demand, share of Jita buy', href: '#demand', value: '80', unit: '%' }] },
]

const person = (name: string, character_id: number) => ({ name, character_id })
const minutes_ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString()

/** What waits for a chief: an assistant's request, one with a single change, and the doctrine requests. */
export const admin_requests: ManageRequestRow[] = [
    { id: 1, screen: 'freight_routes', count: 3, title: '', assistant: 'Claude', created_at: minutes_ago(12), asked_by: person('Tovi Karsk', 90000001) },
    { id: 2, screen: 'srp_amounts', count: 1, title: 'Guardian', assistant: 'Claude', created_at: minutes_ago(130), asked_by: person('Sif Karsk', 90000002) },
    { id: null, screen: 'doctrines', count: 2, title: '', assistant: '', created_at: minutes_ago(1500), asked_by: null },
]

const route = (id: number, title: string, now: number, asked_from = now) =>
    ({ id, title, now, asked_from, new: asked_from + 50, unit: 'ISK per m³', exists: true, hidden: false, outcome: 'asked', why: null })

/** Three freight rates, one of which moved after the pilot asked. */
export const admin_request: ManageRequest = {
    id: 1,
    screen: 'freight_routes',
    count: 3,
    title: '',
    assistant: 'Claude',
    created_at: minutes_ago(12),
    asked_by: person('Tovi Karsk', 90000001),
    state: 'waiting',
    expires_at: minutes_ago(-6 * 24 * 60),
    decided_at: null,
    decided_by: null,
    can_answer: true,
    can_withdraw: false,
    changes: [route(11, 'Jita → Rens', 300), route(12, 'Jita → Hek', 310, 300), route(13, 'Jita → Dodixie', 200)],
}

/** A one-off action that the pilot who asked approves: its values are sentences. */
export const admin_request_one_off: ManageRequest = {
    ...admin_request,
    screen: 'area_tribes',
    count: 1,
    title: 'Mining: fleet on Saturday',
    can_withdraw: true,
    changes: [{
        id: 21,
        title: 'Mining: fleet on Saturday',
        now: '2026-08-15 at 18:00 EVE time, 90 minutes',
        asked_from: '2026-08-15 at 18:00 EVE time, 90 minutes',
        new: '2026-08-15 at 20:00 EVE time, 90 minutes.\nBring a Retriever or a Porpoise. New miners get a ship on the grid.',
        unit: 'text',
        exists: true,
        hidden: false,
        outcome: 'asked',
        why: { reason: 'Half the group can only make it after 20:00.', answers: ['Did the pilot agree to the new time? Yes, 20:00.'], evidence: [], effect: [], warning: '' },
    }],
}

/** What the assistant gave for a price: the second is a bigger step than usual. */
const why = (step = '') => ({
    reason: 'Fuel went up 12% in two weeks, and haulers skip these contracts.',
    warning: step,
    effect: ['105,000 m³ with 1B collateral: 31.5M ISK → 36.8M ISK', '350,000 m³ with 1B collateral: 105.0M ISK → 122.5M ISK'],
    evidence: [{ text: 'Contract 221870431, Jita → Rens: 98,400 m³ for 29,520,000 ISK, finished', url: '' }, { text: 'Oxygen Isotopes at Jita: 912 ISK', url: '' }],
    answers: ['Does the return route change too? No, it runs empty and stays at 200.'],
})

/** The same request with the assistant's reason and evidence. */
export const admin_request_explained: ManageRequest = {
    ...admin_request,
    changes: admin_request.changes.map((change, index) => ({ ...change, why: why(index === 1 ? 'A step of 25%, more than the usual 20%' : '') })),
}

export const admin_assistant_actions: ManageAssistantAction[] = [
    { key: 'srp.amount', label: 'SRP amounts', area: 'ships', needs_approval: true, approver: '', by_pilot: false },
    { key: 'freight.route', label: 'Route prices and limits', area: 'market', needs_approval: true, approver: 'Freighters', by_pilot: false },
    { key: 'buyback.rates', label: 'Buyback shares', area: 'market', needs_approval: false, approver: 'Mining', by_pilot: false },
]

/** An action done right away until three of its changes were undone in a day. */
export const admin_assistant_stopped: ManageAssistantAction = {
    key: 'one_off.change_market_tracking.contracts', label: 'Change market tracking: contracts', area: 'market',
    needs_approval: true, approver: '', by_pilot: true,
}
