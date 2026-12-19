import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'

import FleetMail from '@components/blocks/FleetMail.astro'
import type { FleetMail as FleetMailData, FleetMailOverview } from '@helpers/api.minmatar.org/fleets'

const mail = (overrides: Partial<FleetMailData> = {}): FleetMailData => ({
    id: 1,
    subject: 'Thanks for flying',
    sender_character_id: 7001,
    sender_character_name: 'FC Alpha',
    recipients: 'all',
    role: '',
    recipient_count: 80,
    created_at: '2026-12-19T20:15:00Z',
    counts: { queued: 0, sent: 2, retrying: 0, failed: 0 },
    batches: [],
    refused_character_ids: [],
    refused: [],
    can_retry: false,
    ...overrides,
})

const overview = (overrides: Partial<FleetMailOverview> = {}): FleetMailOverview => ({
    can_mail: true,
    mails_left: 2,
    max_mails: 3,
    max_subject_length: 1000,
    max_body_length: 10000,
    senders: [{ character_id: 7001, character_name: 'FC Alpha', can_send: true }],
    recipient_counts: { all: 80, signed_up: 60, missed: 5 },
    role_counts: { logi_anchor: 2, links: 1, cyno: 3, scout: 0 },
    mails: [],
    ...overrides,
})

const render = async (props: Record<string, unknown>) => {
    const container = await AstroContainer.create()
    return await container.renderToString(FleetMail, {
        props: {
            fleet_id: 12,
            partial_url: '/partials/fleet_mail_component?fleet_id=12',
            add_scope_urls: { 7001: '/add/7001', 7002: '/add/7002' },
            ...props,
        },
    })
}

describe('FleetMail', () => {
    test('shows the form with the length limits and mails left', async () => {
        const html = await render({ overview: overview() })
        expect(html).toContain('name="subject"')
        expect(html).toContain('maxlength="1000"')
        expect(html).toContain('maxlength="10000"')
        expect(html).toContain('name="include_details"')
        expect(html).not.toContain('hx-trigger="every 15s"')
    })

    test('a sender without the mail scope gets an add-permission link, not an option', async () => {
        const html = await render({
            overview: overview({
                senders: [
                    { character_id: 7001, character_name: 'FC Alpha', can_send: true },
                    { character_id: 7002, character_name: 'FC Beta', can_send: false },
                ],
            }),
        })
        expect(html).toContain('href="/add/7002"')
        expect(html).toContain('FC Beta')
        expect(html).not.toContain('<option value="7002"')
    })

    test('with no sender ready the form is hidden', async () => {
        const html = await render({
            overview: overview({ senders: [{ character_id: 7002, character_name: 'FC Beta', can_send: false }] }),
        })
        expect(html).not.toContain('name="subject"')
        expect(html).toContain('href="/add/7002"')
    })

    test('no mails left hides the form', async () => {
        const html = await render({ overview: overview({ mails_left: 0 }) })
        expect(html).not.toContain('name="subject"')
    })

    test('a waiting batch refreshes the block', async () => {
        const html = await render({ overview: overview({ mails: [mail({ counts: { queued: 1, sent: 1, retrying: 0, failed: 0 } })] }) })
        expect(html).toContain('hx-trigger="every 15s"')
    })

    test('a failed batch offers a retry, and charge refusals name the pilots', async () => {
        const html = await render({
            overview: overview({
                mails: [mail({
                    counts: { queued: 0, sent: 1, retrying: 0, failed: 1 },
                    can_retry: true,
                    refused: [{ character_id: 3, character_name: 'Pricey Pilot' }],
                })],
            }),
        })
        expect(html).toContain('name="action" value="retry"')
        expect(html).toContain('Pricey Pilot')
    })

    test('escapes the subject and a draft', async () => {
        const html = await render({
            overview: overview({ mails: [mail({ subject: '<script>x</script>' })] }),
            draft: { body: '</textarea><b>hi</b>' },
        })
        expect(html).not.toContain('<script>x</script>')
        expect(html).not.toContain('</textarea><b>')
    })

    test('a viewer who may not mail sees only a note', async () => {
        const html = await render({ overview: null })
        expect(html).not.toContain('<form')
    })
})
