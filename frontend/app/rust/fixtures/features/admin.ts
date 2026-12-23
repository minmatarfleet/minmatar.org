// Admin's list, as a market chief and as a CEO with nothing else see it.
import type { AdminNavArea } from '@helpers/admin'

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
