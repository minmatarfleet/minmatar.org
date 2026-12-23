// The production PostHog snippet must load the redactor before init and send every event through it,
// so a mumble://name:token@ link on /voice never reaches PostHog.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test, vi } from 'vitest'

vi.mock('@helpers/env', async (original) => ({ ...(await original<object>()), is_prod_mode: () => true }))

import Posthog from '@components/partials/Posthog.astro'

describe('the PostHog snippet', () => {
    test('loads the redactor before posthog.init and passes every event through it', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(Posthog, { props: { user_id: 7 } })
        const redactor = html.indexOf('src="/js/analytics_redact.js"')
        const init = html.indexOf('posthog.init(')
        expect(redactor).toBeGreaterThan(-1)
        expect(init).toBeGreaterThan(redactor)
        expect(html).toMatch(/before_send:\s*function \(event\)[\s\S]*redact_analytics_event\(event\)/)
    })

    test('starts only through the consent helper, opts out when analytics are turned off and back in when turned on', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(Posthog, { props: { user_id: 7 } })
        const start = html.indexOf('function start_posthog()')
        const init = html.indexOf('posthog.init(')
        expect(start).toBeGreaterThan(-1)
        expect(init).toBeGreaterThan(start)
        expect(html).toContain("consent.when_allowed('posthog', start_posthog)")
        expect(html).toMatch(/consent\.when_denied\('posthog'[\s\S]*opt_out_capturing\(\)/)
        expect(html).toMatch(/consent\.when_granted\('posthog'[\s\S]*opt_in_capturing\(\)/)
    })
})
