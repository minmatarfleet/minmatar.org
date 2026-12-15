// @vitest-environment node
//
// The fleet pages no longer play sounds: the d-scan button and fleet creation
// were silent-by-default surprises. The clips live on /brand as a soundboard.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'

import Page from '@/pages/brand.astro'
import { brandSounds } from '@/data/brand/assets'

const SRC = resolve(__dirname, '../../src')

beforeEach(() => {
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 404 })))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

describe('brand soundboard', () => {
    test('has a button and a clip for every sound', async () => {
        const container = await AstroContainer.create()
        const response = await container.renderToResponse(Page, {
            request: new Request('http://localhost/brand/'),
        })
        const html = await response.text()
        const board = html.slice(html.indexOf('id="sounds"'))

        expect(html).toContain('id="sounds"')
        brandSounds.forEach(({ name, url }, index) => {
            expect(board).toContain(`x-on:click="play(${index})"`)
            expect(board).toContain(`x-ref="sound_${index}" src="${url}"`)
            expect(board).toContain(name.replace("'", '&#39;'))
        })
    })

    test('the fleet pages play no sounds', () => {
        for (const file of ['components/partials/FooterScripts.astro', 'components/blocks/FleetCompositionBlock.astro']) {
            const source = readFileSync(resolve(SRC, file), 'utf8')
            expect(source, file).not.toContain('/sounds/')
            expect(source, file).not.toContain('play_sound')
        }
    })
})
