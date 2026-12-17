import { afterEach, describe, expect, it, vi } from 'vitest'

import { api_request } from '@helpers/api.minmatar.org/client'
import {
    FEATURE_DENIAL_REASONS,
    feature_denied_body_message,
    feature_denied_message,
    status_denied_messages,
} from '@helpers/feature_denied'
import { ui } from '@i18n/ui'

const URL = 'http://app:8000/api/fleets/audiences'

function denied(reason?: string) {
    const body: Record<string, string> = { detail: 'feature_denied', feature: 'fleets.create' }
    if (reason !== undefined)
        body.reason = reason
    return new Response(JSON.stringify(body), { status: 403 })
}

async function message_for(response: Response) {
    vi.stubGlobal('fetch', vi.fn(async () => response))
    try {
        await api_request(URL, { token: 't', error: 'Error loading audiences' })
    } catch (error) {
        return (error as Error).message
    }
    throw new Error('expected a rejection')
}

describe('feature_denied_message', () => {
    it('has a message for every reason the backend sends', () => {
        for (const reason of FEATURE_DENIAL_REASONS)
            expect(ui.en[`feature_denied.${reason}`]).toBeTruthy()
    })

    it('tells an On Leave pilot why and who restores them', () => {
        expect(feature_denied_message('on_leave')).toMatch(/On Leave.*CEO/)
    })

    it('falls back to the generic message for an unknown or missing reason', () => {
        const generic = ui.en['feature_denied.not_eligible']
        expect(feature_denied_message('something_new')).toBe(generic)
        expect(feature_denied_message(undefined)).toBe(generic)
    })

    it('ignores bodies that are not feature denials', () => {
        expect(feature_denied_body_message({ detail: 'Fleet not found' })).toBeNull()
        expect(feature_denied_body_message(null)).toBeNull()
    })
})

describe('status_denied_messages', () => {
    it('gives the LP order book a sentence for each status reason, and none for role reasons', () => {
        const messages = status_denied_messages()
        expect(messages.on_leave).toBe(ui.en['feature_denied.on_leave'])
        expect(messages.alumni).toBe(ui.en['feature_denied.alumni'])
        expect(messages.account_inactive).toBe(ui.en['feature_denied.account_inactive'])
        expect(messages.not_eligible).toBeUndefined()
        expect(messages.affiliation).toBeUndefined()
    })
})

describe('api client on a feature 403', () => {
    afterEach(() => {
        vi.unstubAllGlobals()
    })

    it('says the pilot is On Leave instead of feature_denied', async () => {
        const message = await message_for(denied('on_leave'))
        expect(message).toBe(`Error loading audiences: ${ui.en['feature_denied.on_leave']}`)
        expect(message).not.toContain('feature_denied')
    })

    it('says alumni and deactivated accounts apart', async () => {
        expect(await message_for(denied('alumni'))).toContain(ui.en['feature_denied.alumni'])
        expect(await message_for(denied('account_inactive'))).toContain(ui.en['feature_denied.account_inactive'])
    })

    it('gives a readable message when an older backend sends no reason', async () => {
        expect(await message_for(denied())).toContain(ui.en['feature_denied.not_eligible'])
    })
})
