import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

import { parse_shard, plan_steps, related_tests, run_limited, shard_tests, spec_timings } from '../e2e/pool.mjs'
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
    const specs = ['a', 'b', 'c', 'd', 'e', 'f'].map((name) => `/specs/${name}.e2e.mjs`)
    // c takes as long as all the others together; f isn't timed yet.
    const timings = { 'a.e2e.mjs': 10, 'b.e2e.mjs': 20, 'c.e2e.mjs': 60, 'd.e2e.mjs': 20, 'e.e2e.mjs': 5 }
    const tests = [
        ...specs.flatMap((file) => [t(file, `${file} 1`), t(file, `${file} 2`)]),
        ...Array.from({ length: 60 }, (_, i) => t('/specs/smoke.e2e.mjs', `GET /p${i}/ as member`, true)),
    ]
    const shards = (total: number) => Array.from({ length: total }, (_, i) => shard_tests(tests, { index: i + 1, total }, timings))
    const specs_of = (part: typeof tests) => [...new Set(part.filter((test) => !test.read_only).map((test) => test.file))]

    it.each([1, 2, 3, 5, 80])('puts every test in exactly one of %i shards, in the usual order', (total) => {
        const parts = shards(total)
        expect(parts.flat()).toHaveLength(tests.length)
        expect(new Set(parts.flat())).toEqual(new Set(tests))
        for (const part of parts) expect(part).toEqual(tests.filter((test) => part.includes(test)))
        expect(shards(total)).toEqual(parts)
    })

    it('splits specs that write into runs of neighbours, even ones that share a persona', () => {
        expect(shards(3).map(specs_of)).toEqual([specs.slice(0, 2), specs.slice(2, 3), specs.slice(3)])
    })

    it('never splits one spec', () => {
        for (const total of [2, 3, 5, 80]) expect(shards(total).flatMap(specs_of)).toEqual(specs)
    })

    it('fills the lighter shards with the page loads, so they take about as long', () => {
        const seconds = (part: typeof tests) =>
            specs_of(part).reduce((sum, file) => sum + (timings[file.slice(7) as keyof typeof timings] ?? 5), 0)
            + part.filter((test) => test.read_only).length * 0.6
        const [first, second, third] = shards(3).map(seconds)
        expect(second).toBe(60)
        expect(Math.abs(first - third)).toBeLessThan(1)
    })

    it('splits by test count when no spec has a time', () => {
        expect([1, 2].map((index) => specs_of(shard_tests(tests, { index, total: 2 })))).toEqual([specs.slice(0, 3), specs.slice(3)])
        const zero = Object.fromEntries(specs.map((file) => [file.slice(7), 0]))
        expect(shard_tests(tests, { index: 1, total: 1 }, zero)).toEqual(tests)
    })

    it('reads I/N and refuses anything else', () => {
        expect(parse_shard('2/3')).toEqual({ index: 2, total: 3 })
        expect(parse_shard(undefined)).toBeNull()
        for (const bad of ['0/2', '3/2', '2', 'a/b', '1/2/3']) expect(() => parse_shard(bad)).toThrow('expected I/N')
    })
})

describe('spec_timings', () => {
    it('adds up the seconds of each spec, across shards', () => {
        const at = 'frontend/app/testing/e2e/specs/'
        expect(spec_timings([
            { name: `${at}b.e2e.mjs > one > two`, seconds: 1.4 },
            { name: `${at}a.e2e.mjs > one`, seconds: 3 },
            { name: `${at}b.e2e.mjs > three`, seconds: 2.2 },
            { name: `${at}b.e2e.mjs > skipped` },
        ])).toEqual({ 'a.e2e.mjs': 3, 'b.e2e.mjs': 4 })
    })
})
