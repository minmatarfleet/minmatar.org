// @vitest-environment node
//
// The summary over all industry orders was removed. Its address would otherwise match /industry/orders/[id].
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import SummaryPage from '@/pages/industry/orders/summary.astro'

test('the old order summary address opens the orders list', async () => {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(SummaryPage, {
        request: new Request('http://localhost/industry/orders/summary/?applied=1&order_ids=5'),
    })

    expect(response.status).toBe(301)
    expect(response.headers.get('location')).toMatch(/^\/industry\/orders\/?$/)
})
