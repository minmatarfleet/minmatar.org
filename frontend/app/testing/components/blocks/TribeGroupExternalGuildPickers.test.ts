// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import Pickers from '@components/blocks/TribeGroupExternalGuildPickers.astro'

async function render(props: Record<string, unknown>) {
    const container = await AstroContainer.create()
    return container.renderToString(Pickers, {
        request: new Request('http://localhost:4321/'),
        props,
    })
}

test('when Discord cannot be read, the bound role and channel are still sent', async () => {
    const html = await render({ options: null, role_id: '111', channel_id: '801' })

    expect(html).toMatch(/type="hidden" name="member_role_id" value="111"/)
    expect(html).toMatch(/type="hidden" name="alert_channel_id" value="801"/)
})

test('a bound role the bot can no longer give stays selected', async () => {
    const html = await render({
        options: { roles: [{ id: '222', name: 'Other' }], channels: [] },
        role_id: '111',
        role_name: 'Fisherman',
    })

    expect(html).toMatch(/<option value="111" selected[^>]*>\s*Fisherman/)
})
