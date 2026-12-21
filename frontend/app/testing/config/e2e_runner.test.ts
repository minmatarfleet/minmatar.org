import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

import { parse_shard, plan_steps, related_tests, run_limited, shard_tests, writer_groups } from '../e2e/pool.mjs'
import { is_abi_mismatch, load_error, native_module_problems, native_packages } from '../e2e/preflight.mjs'

const t = (file: string, title: string, read_only = false) => ({ file, title, read_only, body: async () => {} })

describe('plan_steps', () => {
    it('keeps every test alone and in order at concurrency 1', () => {
        const tests = [t('a', 'x'), t('s', 'GET / as member', true), t('s', 'GET /f/ as member', true)]
        expect(plan_steps(tests, 1)).toEqual(tests.map((test) => [test]))
    })

    it('groups only consecutive read-only tests, leaving writers in their place', () => {
        const write_1 = t('a', 'writes 1')
        const read_1 = t('s', 'GET / as member', true)
        const read_2 = t('s', 'GET /f/ as member', true)
        const write_2 = t('z', 'writes 2')
        const read_3 = t('z2', 'GET /x/ as admin', true)
        expect(plan_steps([write_1, read_1, read_2, write_2, read_3], 4)).toEqual([[write_1], [read_1, read_2], [write_2], [read_3]])
    })
})

describe('run_limited', () => {
    it('never runs more than the limit at once and keeps the input order', async () => {
        let running = 0
        let peak = 0
        const delays = [30, 5, 20, 1, 10, 15]
        const results = await run_limited(delays, 3, async (delay: number) => {
            running += 1
            peak = Math.max(peak, running)
            await new Promise((resolve) => setTimeout(resolve, delay))
            running -= 1
            return delay * 2
        })
        expect(peak).toBe(3)
        expect(results).toEqual(delays.map((delay) => delay * 2))
    })
})

describe('related_tests', () => {
    const changed = '/specs/new.e2e.mjs'
    const sources: Record<string, string> = {
        [changed]: "await visit('member', '/tribes/1/roster/')",
        '/specs/chief.e2e.mjs': "await visit('member', '/tribes/2/')",
        '/specs/other.e2e.mjs': "await visit('admin', '/market/')",
    }
    const tests = [
        t('/specs/chief.e2e.mjs', 'chief seats'),
        t(changed, 'new spec'),
        t('/specs/other.e2e.mjs', 'market'),
        t('/specs/smoke.e2e.mjs', 'GET /tribes/1/roster/ as admin', true),
        t('/specs/smoke.e2e.mjs', 'GET /market/ as member', true),
    ]

    it('runs the changed specs, writers sharing a persona, and smoke loads of the same page', () => {
        const titles = related_tests(tests, [changed], (file: string) => sources[file] ?? null).map((test) => test.title)
        expect(titles).toEqual(['chief seats', 'new spec', 'GET /tribes/1/roster/ as admin'])
    })

    it('runs nothing when no changed file is a spec', () => {
        expect(related_tests(tests, ['/specs/none.e2e.mjs'], () => null)).toEqual([])
    })
})

describe('preflight', () => {
    it('recognises a module built for another Node', () => {
        expect(is_abi_mismatch('was compiled against a different Node.js version using NODE_MODULE_VERSION 127')).toBe(true)
        expect(is_abi_mismatch('Cannot find module better-sqlite3')).toBe(false)
    })

    it('reports only modules built for another Node, from their compiled binaries', () => {
        const app = mkdtempSync(join(tmpdir(), 'preflight-'))
        try {
            expect(native_module_problems(app, { rebuild: false })).toEqual([])
            // A binary that isn't a Node module fails to load for another reason: not reported.
            mkdirSync(join(app, 'node_modules/fake-native/build/Release'), { recursive: true })
            writeFileSync(join(app, 'node_modules/fake-native/package.json'), '{"name":"fake-native"}')
            writeFileSync(join(app, 'node_modules/fake-native/build/Release/fake.node'), 'not a binary')
            expect(native_packages(app)).toEqual(['fake-native'])
            expect(load_error(app, 'fake-native')).not.toBe('')
            expect(native_module_problems(app, { rebuild: false })).toEqual([])
        } finally {
            rmSync(app, { recursive: true, force: true })
        }
    })
})

describe('shard_tests', () => {
    const sources: Record<string, string> = {
        '/specs/a.e2e.mjs': "await visit('admin', '/market/')",
        '/specs/b.e2e.mjs': "await visit('member', '/fleets/1?tab=x')",
        '/specs/c.e2e.mjs': "const PATH = '/fleets/1#info'\nawait visit('fc', PATH)",
        '/specs/d.e2e.mjs': "await visit('applicant', '/join/')",
    }
    const read = (file: string) => sources[file] ?? null
    const tests = [
        ...Object.keys(sources).flatMap((file) => [t(file, `${file} 1`), t(file, `${file} 2`)]),
        ...Array.from({ length: 40 }, (_, i) => t('/specs/smoke.e2e.mjs', `GET /p${i}/ as member`, true)),
    ]
    const shards = (total: number) => Array.from({ length: total }, (_, i) => shard_tests(tests, { index: i + 1, total }, read))

    it.each([1, 2, 3, 7, 60])('puts every test in exactly one of %i shards, in the usual order', (total) => {
        const parts = shards(total)
        expect(parts.flat()).toHaveLength(tests.length)
        expect(new Set(parts.flat())).toEqual(new Set(tests))
        for (const part of parts) expect(part).toEqual(tests.filter((test) => part.includes(test)))
        expect(shards(total)).toEqual(parts)
    })

    it('keeps specs that write and share a page or a persona together', () => {
        const groups = writer_groups(tests, read).map((group) => [...group].sort())
        expect(groups).toContainEqual(['/specs/b.e2e.mjs', '/specs/c.e2e.mjs'])
        expect(groups).toHaveLength(3)
        const by_persona = { ...sources, '/specs/d.e2e.mjs': "const WHO = 'admin'\nawait visit(WHO, '/join/')" }
        expect(writer_groups(tests, (file: string) => by_persona[file as keyof typeof by_persona]).map((group) => [...group].sort()))
            .toContainEqual(['/specs/a.e2e.mjs', '/specs/d.e2e.mjs'])
    })

    it('fills the lighter shard with the page loads', () => {
        const [first, second] = shards(2)
        const seconds = (part: typeof tests) => part.reduce((sum, test) => sum + (test.read_only ? 0.75 : 2.5), 0)
        expect(Math.abs(seconds(first) - seconds(second))).toBeLessThan(2.5)
    })

    it('reads I/N and refuses anything else', () => {
        expect(parse_shard('2/3')).toEqual({ index: 2, total: 3 })
        expect(parse_shard(undefined)).toBeNull()
        for (const bad of ['0/2', '3/2', '2', 'a/b', '1/2/3']) expect(() => parse_shard(bad)).toThrow('expected I/N')
    })
})
