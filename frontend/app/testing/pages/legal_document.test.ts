// @vitest-environment node
/**
 * The legal pages mark the document you are on in the Privacy / Terms switcher
 * and open with a table of contents that links to each numbered section (#3428).
 */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test, vi } from 'vitest'

vi.mock('@helpers/request_user', () => ({
    get_request_user: () => ({ auth_token: '', user: null }),
}))

import Terms from '../../src/pages/legal/terms.astro'

test('terms page lists its sections and links each to its heading', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(Terms, { request: new Request('http://localhost/legal/terms/') })

    expect(html).toMatch(/<a[^>]*href="\/legal\/terms\/"[^>]*aria-current="page"/)
    expect(html).toContain('aria-label="Contents"')
    expect(html).toMatch(/<a href="#section-1"[^>]*>1\. Who operates the Site<\/a>/)
    expect(html).toMatch(/<h2[^>]*id="section-1"[^>]*>1\. Who operates the Site<\/h2>/)
})
