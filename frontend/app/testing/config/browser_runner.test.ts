import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { backend_python } from '../e2e/stack.mjs'
import { fetch_offsite, installed_chromium, launch_chromium, npm_copy, parse_cdn_url } from '../helpers/browser.mjs'
import { related_stories } from '../../rust/related.mjs'
import { replay_failed } from '../../rust/replay.mjs'

let dir = ''

beforeEach(() => {
    dir = mkdtempSync(join(tmpdir(), 'browser-runner-'))
})

afterEach(() => {
    rmSync(dir, { recursive: true, force: true })
    vi.unstubAllEnvs()
})

function put(path: string, text = '') {
    const full = join(dir, path)
    mkdirSync(dirname(full), { recursive: true })
    writeFileSync(full, text)
    return full
}

const ALPINE = 'https://cdn.jsdelivr.net/npm/alpinejs@3.16.0/dist/cdn.min.js'

describe('launch_chromium', () => {
    const missing = new Error("browserType.launch: Executable doesn't exist at /opt/x")

    it('uses the Chromium of Playwright when it is installed', async () => {
        const launch = vi.fn().mockResolvedValue('browser')
        expect(await launch_chromium({ launch }, '/opt/chromium')).toBe('browser')
        expect(launch.mock.calls).toEqual([[]])
    })

    it('falls back to the Chromium of the machine', async () => {
        const launch = vi.fn().mockRejectedValueOnce(missing).mockResolvedValue('browser')
        expect(await launch_chromium({ launch }, '/opt/chromium')).toBe('browser')
        expect(launch).toHaveBeenLastCalledWith({ executablePath: '/opt/chromium' })
    })

    it('fails as before with no other Chromium, or for another reason', async () => {
        await expect(launch_chromium({ launch: vi.fn().mockRejectedValue(missing) }, undefined)).rejects.toThrow("doesn't exist")
        const launch = vi.fn().mockRejectedValue(new Error('crashed'))
        await expect(launch_chromium({ launch }, '/opt/chromium')).rejects.toThrow('crashed')
        expect(launch).toHaveBeenCalledTimes(1)
    })

    it('finds the Chromium a container keeps', () => {
        expect(installed_chromium(dir)).toBeUndefined()
        expect(installed_chromium('')).toBeUndefined()
        const path = put('chromium')
        expect(installed_chromium(dir)).toBe(path)
    })
})

describe('the CDN libraries', () => {
    it('come from npm when the network stalls, before the page gives up at 30s', async () => {
        const waits: number[] = []
        const fetch = vi.fn(async ({ timeout = 30_000 } = {}) => {
            waits.push(timeout)
            throw new Error('Timeout')
        })
        const copy = vi.fn().mockResolvedValue('from npm')
        expect(await fetch_offsite({ fetch, request: () => ({ url: () => ALPINE }) }, copy)).toBe('from npm')
        expect(waits).toHaveLength(2)
        expect(waits[0] + waits[1]).toBeLessThan(20_000)
    })

    it('reads only pinned npm files on jsDelivr', () => {
        expect(parse_cdn_url(ALPINE)).toEqual({ spec: 'alpinejs@3.16.0', file: 'dist/cdn.min.js' })
        expect(parse_cdn_url('https://cdn.jsdelivr.net/npm/@alpinejs/focus@3.16.0/dist/cdn.min.js')).toEqual({ spec: '@alpinejs/focus@3.16.0', file: 'dist/cdn.min.js' })
        for (const url of [
            'https://example.com/npm/alpinejs@3.16.0/dist/cdn.min.js',
            'https://cdn.jsdelivr.net/npm/alpinejs@3/dist/cdn.min.js',
            'https://cdn.jsdelivr.net/npm/alpinejs@3.16.0/%2E%2E%2F%2E%2E%2Fsecret.js',
        ]) expect(parse_cdn_url(url)).toBeNull()
    })

    it('serves a downloaded package, and its plain file when it ships no .min one', async () => {
        put('alpinejs@3.16.0/dist/cdn.js', 'plain')
        put('swiper@11.2.10/swiper-bundle.min.css', 'styles')
        const script = await npm_copy(ALPINE, dir)
        expect(script?.body.toString()).toBe('plain')
        expect(script?.headers['content-type']).toBe('text/javascript')
        const styles = await npm_copy('https://cdn.jsdelivr.net/npm/swiper@11.2.10/swiper-bundle.min.css', dir)
        expect(styles?.headers['content-type']).toBe('text/css')
        expect(await npm_copy('https://cdn.jsdelivr.net/npm/swiper@11.2.10/none.js', dir)).toBeNull()
        expect(await npm_copy('https://example.com/a.js', dir)).toBeNull()
    })

    it('downloads a package once, and gives up quietly when npm cannot', async () => {
        const bin = join(dir, 'bin')
        put('package/dist/cdn.min.js', 'from npm')
        // Stands in for npm: packs the folder above, or fails for another name.
        const npm = put('bin/npm', `#!/bin/sh\ncase "$2" in alpinejs@*) ;; *) exit 1 ;; esac\necho run >> "${dir}/runs"\ntar -czf "$5/a.tgz" -C "${dir}" package\necho a.tgz\n`)
        chmodSync(npm, 0o755)
        vi.stubEnv('PATH', `${bin}:${process.env.PATH}`)
        const cache = join(dir, 'cache')
        const [first, second] = await Promise.all([npm_copy(ALPINE, cache), npm_copy(ALPINE, cache)])
        expect(first?.body.toString()).toBe('from npm')
        expect(second?.body.toString()).toBe('from npm')
        expect(existsSync(join(cache, 'alpinejs@3.16.0/dist/cdn.min.js'))).toBe(true)
        expect(readFileSync(join(dir, 'runs'), 'utf8')).toBe('run\n')
        expect(await npm_copy('https://cdn.jsdelivr.net/npm/htmx.org@1.9.10/dist/htmx.min.js', cache)).toBeNull()
    })

    const route = (fetch: () => Promise<unknown>) => ({ fetch: vi.fn(fetch), request: () => ({ url: () => ALPINE }) })
    const answer = (status: number) => ({ status: () => status, headers: () => ({}), body: async () => 'cdn' })

    it('uses the CDN when it answers, after one retry', async () => {
        const copy = vi.fn()
        let calls = 0
        const flaky = route(async () => answer((calls += 1) === 1 ? 503 : 200))
        expect(await fetch_offsite(flaky, copy)).toEqual({ status: 200, headers: {}, body: 'cdn' })
        expect(copy).not.toHaveBeenCalled()
    })

    it('uses the npm copy when the CDN is refused', async () => {
        const refused = route(async () => { throw new Error('ERR_TUNNEL_CONNECTION_FAILED') })
        const copy = vi.fn().mockResolvedValue({ status: 200 })
        expect(await fetch_offsite(refused, copy)).toEqual({ status: 200 })
        expect(refused.fetch).toHaveBeenCalledTimes(2)
        expect(copy).toHaveBeenCalledWith(ALPINE)
    })
})

describe('related_stories', () => {
    beforeEach(() => {
        put('tsconfig.json', '{ "compilerOptions": { "paths": { "@components/*": ["src/components/*"], "@/*": ["./src/*"] } } }')
        put('src/components/Button.astro')
        put('src/components/Card.astro', "---\nimport Button from './Button.astro'\n---")
        put('src/helpers/price.ts', 'export const price = 1')
        put('src/components/Price.astro', "---\nimport { price } from '@/helpers/price'\n---")
        put('rust/fixtures/ship.json', '{}')
        put('rust/stories/Card.stories.ts', "import Card from '@components/Card.astro'")
        put('rust/stories/Price.stories.ts', "import Price from '@components/Price.astro'\nimport ship from '../fixtures/ship.json'")
    })

    it('follows imports from the changed file to the stories', () => {
        expect(related_stories(dir, ['src/components/Button.astro'])).toEqual(['rust/stories/Card.stories.ts'])
        expect(related_stories(dir, ['src/helpers/price.ts'])).toEqual(['rust/stories/Price.stories.ts'])
        expect(related_stories(dir, ['rust/fixtures/ship.json'])).toEqual(['rust/stories/Price.stories.ts'])
    })

    it('runs a changed story, not a deleted one, and nothing for an unused file', () => {
        expect(related_stories(dir, ['rust/stories/Card.stories.ts', 'rust/stories/Gone.stories.ts'])).toEqual(['rust/stories/Card.stories.ts'])
        expect(related_stories(dir, ['src/pages/index.astro'])).toEqual([])
    })

    it('runs every story for a file they all load', () => {
        expect(related_stories(dir, ['src/styles/base.scss'])).toBe('all')
        expect(related_stories(dir, ['.storybook/preview.ts'])).toBe('all')
    })
})

describe('replay_failed', () => {
    const ok = { story: 'a', status: 'ok' }
    const failed = { story: 'b', status: 'failed' }

    it('replaces a failure with its second result, passed or failed', async () => {
        vi.spyOn(console, 'log').mockImplementation(() => {})
        const play = vi.fn(async (stories: string[]) => stories.map((story) => ({ story, status: 'ok' })))
        expect(await replay_failed([ok, failed], play)).toEqual([ok, { story: 'b', status: 'ok' }])
        expect(play).toHaveBeenCalledExactlyOnceWith(['b'])
        expect(await replay_failed([ok, failed], async () => [failed])).toEqual([ok, failed])
    })

    it('plays nothing again when every story passed', async () => {
        const play = vi.fn()
        expect(await replay_failed([ok], play)).toEqual([ok])
        expect(play).not.toHaveBeenCalled()
    })
})

describe('backend_python', () => {
    it('uses the linked virtualenv before asking pipenv, and E2E_PYTHON before both', () => {
        vi.stubEnv('E2E_PYTHON', '')
        const python = put('venv/bin/python')
        mkdirSync(join(dir, 'backend'))
        symlinkSync(join(dir, 'venv'), join(dir, 'backend/.venv'))
        expect(backend_python(dir)).toBe(join(dir, 'backend/.venv/bin/python'))
        vi.stubEnv('E2E_PYTHON', python)
        expect(backend_python(dir)).toBe(python)
    })
})
