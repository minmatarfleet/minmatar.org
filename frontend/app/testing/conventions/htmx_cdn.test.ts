// htmx loads from jsDelivr, like the site's other CDN libraries. From unpkg it
// intermittently failed to load in CI ("htmx is not defined" in e2e and Rust).
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, test } from 'vitest'

const APP = resolve(__dirname, '../..')
const HTMX = '<script defer src="https://cdn.jsdelivr.net/npm/htmx.org@1.9.10/dist/htmx.min.js"></script>'
function loads_htmx_from_jsdelivr(file: string) {
    const source = readFileSync(resolve(APP, file), 'utf8')
    expect(source).toContain(HTMX)
    expect(source).not.toContain('unpkg.com')
}

describe('htmx CDN', () => {
    test('the site head loads the pinned htmx from jsDelivr', () => {
        loads_htmx_from_jsdelivr('src/components/partials/HeadScripts.astro')
    })

    test('the guest head loads the pinned htmx from jsDelivr', () => {
        loads_htmx_from_jsdelivr('src/components/partials/GuestsHeadScripts.astro')
    })

    test('the Rust preview loads the pinned htmx from jsDelivr', () => {
        loads_htmx_from_jsdelivr('.storybook/preview-head.html')
    })
})
