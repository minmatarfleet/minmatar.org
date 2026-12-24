import { describe, expect, it } from 'vitest'
import { admin_ask, claude_chat_url } from '@helpers/admin_ask'
import { MANAGE_SCREENS } from '@helpers/manage'

describe('Ask Claude in Admin', () => {
    it('is on the screens where one sentence saves many clicks, and on no other', () => {
        const asked = MANAGE_SCREENS.map(({ key }) => key).filter((screen) => admin_ask({ screen }))
        expect(asked.sort()).toEqual(['campaigns', 'doctrines', 'freight_routes', 'guides', 'help_tickets', 'industry_settings', 'srp_amounts'])
    })

    it('is on the requirements of a corporation and a tribe group, not on their other sections', () => {
        expect(admin_ask({ corporation_id: 1, section: 'requirements' })?.tool).toBe('change_corporation_requirement')
        expect(admin_ask({ tribe_group_id: 1, section: 'requirements' })?.tool).toBe('change_group_requirement')
        expect(admin_ask({ corporation_id: 1, section: 'page' })).toBeNull()
        expect(admin_ask({ changes: true })).toBeNull()
        expect(admin_ask({})).toBeNull()
    })

    it('keeps every character of a request in the link', () => {
        const request = 'raise Jita & Amarr by 50% + 1?\n#2'
        const url = new URL(claude_chat_url(request))
        expect(url.origin + url.pathname).toBe('https://claude.ai/new')
        expect(url.searchParams.get('q')).toBe(request)
    })
})
