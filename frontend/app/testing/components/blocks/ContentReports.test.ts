import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import ContentReports from '@components/blocks/our_content/ContentReports.astro'

test('campaigns and markets say ISK once', async () => {
    const container = await AstroContainer.create()
    const html = (await container.renderToString(ContentReports)).replaceAll('&nbsp;', ' ').replaceAll('\u00a0', ' ')

    expect(html).toMatch(/95\.6B ISK destroyed, YC128/)
    expect(html).toMatch(/1\.43T ISK sold/)
    expect(html).not.toMatch(/ISK\s+ISK/)
})
