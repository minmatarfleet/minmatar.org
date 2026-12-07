import { expect, test } from 'vitest'
import { readFileSync } from 'node:fs'

// #3458 OPS-14: a double-tapped Share queued a second submit and posted the
// report twice. The page needs a signed-in pilot with intel gates and the
// recent-intel API, so this reads the form's attributes from the source.
test('the d-scan share form disables Share while it posts', () => {
    const page = readFileSync('src/pages/dscan/index.astro', 'utf8')
    const form = page.slice(page.indexOf('<form'), page.indexOf('>', page.indexOf('hx-post={SHARE_URL}')))

    expect(form).toContain('hx-post={SHARE_URL}')
    expect(form).toContain('hx-disabled-elt="find button[type=submit]"')
})
