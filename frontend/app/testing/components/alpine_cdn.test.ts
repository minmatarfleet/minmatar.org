// When Alpine core loads relative to the deferred scripts (htmx, tippy).
//
// Runs AlpineCdn's inline script against a stand-in document. An x-init that
// calls htmx throws "htmx is not defined" if Alpine starts before htmx has
// run, which is any time before DOMContentLoaded.

import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const SOURCE = readFileSync(fileURLToPath(new URL('../../src/components/partials/AlpineCdn.astro', import.meta.url)), 'utf8')
const SCRIPT = SOURCE.match(/<script is:inline>([\s\S]*?)<\/script>/)![1]

interface FakeScript { src: string, onload: () => void, onerror: () => void }

function run_loader(ready_state: DocumentReadyState) {
    const appended: FakeScript[] = []
    const listeners: (() => void)[] = []
    const fake_document = {
        readyState: ready_state,
        addEventListener: (name: string, listener: () => void) => { if (name === 'DOMContentLoaded') listeners.push(listener) },
        createElement: () => ({}),
        head: { appendChild: (script: FakeScript) => { appended.push(script) } },
    }
    new Function('window', 'document', SCRIPT)({}, fake_document)
    return {
        core_requested: () => appended.some((s) => s.src.includes('/alpinejs@')),
        /** Finish every script requested so far, and the ones they lead to. */
        finish_loading: () => { for (let i = 0; i < appended.length; i++) appended[i].onload() },
        set_ready_state: (state: DocumentReadyState) => { fake_document.readyState = state },
        content_loaded: () => { listeners.splice(0).forEach((listener) => listener()) },
    }
}

describe('AlpineCdn', () => {
    it('holds Alpine while deferred scripts are still running', () => {
        const page = run_loader('loading')
        // The parser is done, so readyState is interactive, but htmx (defer) hasn't run yet.
        page.set_ready_state('interactive')
        page.finish_loading()
        expect(page.core_requested()).toBe(false)
        page.content_loaded()
        expect(page.core_requested()).toBe(true)
    })

    it('loads Alpine at once when the plugins finish after DOMContentLoaded', () => {
        const page = run_loader('loading')
        page.set_ready_state('interactive')
        page.content_loaded()
        page.finish_loading()
        expect(page.core_requested()).toBe(true)
    })

    it('does not wait for an event that already fired when a navigation adds the script', () => {
        const page = run_loader('complete')
        page.finish_loading()
        expect(page.core_requested()).toBe(true)
    })
})
