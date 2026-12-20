// @vitest-environment node
//
// The "Sneak with present" art was retired: it was too close to a panel of the
// Safely Endangered webcomic (a grey rat holding out a red gift with a yellow
// ribbon). It must not come back on /brand or anywhere else on the site.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { existsSync, readdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'

import Page from '@/pages/brand.astro'
import { mascotAssets } from '@/data/brand/assets'

const PUBLIC = resolve(__dirname, '../../public')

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

describe('brand mascots', () => {
    test('the present art is not offered on /brand', async () => {
        const container = await AstroContainer.create()
        const response = await container.renderToResponse(Page, {
            request: new Request('http://localhost/brand/'),
        })
        const html = await response.text()

        expect(html).not.toContain('sneak-present')
        expect(mascotAssets.map(({ name }) => name)).not.toContain('Sneak present')
    })

    test('the present art is not served', () => {
        const images = readdirSync(resolve(PUBLIC, 'images'))
        expect(images.filter((name) => name.startsWith('sneak-present'))).toEqual([])
    })

    test('every mascot image on /brand exists', () => {
        for (const row of mascotAssets) {
            for (const [key, path] of Object.entries(row)) {
                if (key === 'name' || key === 'description' || typeof path !== 'string') continue
                expect(existsSync(resolve(PUBLIC, `.${path}`)), `${row.name} ${key}`).toBe(true)
            }
        }
    })
})
