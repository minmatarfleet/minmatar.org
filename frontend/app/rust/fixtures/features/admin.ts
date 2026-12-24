// Admin's list, as a market chief and as a CEO with nothing else see it.
import type { AdminListRow } from '@components/blocks/admin/AdminList.astro'
import { get_corporation_logo } from '@helpers/eve_image'
import type { ManageChange } from '@dtypes/api.minmatar.org'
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
    user_name: 'Sif Karsk', character_id: 2112625428, can_undo: true, undone: false,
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
