// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, it } from 'vitest'

import Grants from '@components/blocks/TribeGroupGrantsSettings.astro'

async function render(can_grant: boolean) {
    const container = await AstroContainer.create()
    return container.renderToString(Grants, {
        request: new Request('http://localhost:4321/'),
        props: {
            tribe_id: 1,
            group_id: 2,
            config: {
                group_id: 2,
                can_grant,
                grants: [{ code: 'fleets.x', label: 'Fleet thing', description: '', granted: true, available: true }],
            },
        },
    })
}

describe('TribeGroupGrantsSettings', () => {
    it('lets a superuser change and save the grants', async () => {
        const html = await render(true)

        expect(html).toContain('Save features')
        expect(html).not.toContain('Only superusers can change these.')
        expect(html).not.toMatch(/<input[^>]*name="grant"[^>]*disabled/)
    })

    it('shows the grants read-only to other staff', async () => {
        const html = await render(false)

        expect(html).not.toContain('Save features')
        expect(html).toContain('Only superusers can change these.')
        expect(html).toMatch(/<input[^>]*name="grant"[^>]*disabled/)
    })
})
