// The server reads its settings when it starts: a build must not write their values into its files.
import { afterEach, expect, test, vi } from 'vitest'
import { build, type Plugin } from 'vite'
import config from '../../astro.config.mjs'
import { read_at_runtime } from '../../runtime_env.mjs'

const plugin = (config.vite!.plugins as any[]).flat().find((p) => p?.name === 'fl33t:runtime-env') as Plugin

async function built(ssr: boolean): Promise<string> {
    const result = await build({
        configFile: false,
        envFile: false,
        logLevel: 'silent',
        plugins: [{
            name: 'entry',
            resolveId: (id) => id === 'entry' ? '\0entry.js' : undefined,
            load: (id) => id === '\0entry.js' ? 'export const secret = import.meta.env.SHARED_SECRET' : undefined,
        }, plugin],
        build: {
            write: false,
            minify: false,
            ssr,
            rollupOptions: { input: 'entry', preserveEntrySignatures: 'strict' },
        },
    } as any) as any
    return [result].flat().flatMap((r: any) => r.output).map((o: any) => o.code ?? '').join('\n')
}

afterEach(() => vi.unstubAllEnvs())

test('a server build reads a secret when it runs and never holds its value', async () => {
    vi.stubEnv('SHARED_SECRET', 'the-build-value')
    const code = await built(true)
    expect(code).toContain('process.env.SHARED_SECRET')
    expect(code).not.toContain('the-build-value')
})

test('browser code gets neither the value nor process.env', async () => {
    vi.stubEnv('SHARED_SECRET', 'the-build-value')
    const code = await built(false)
    expect(code).not.toContain('process.env')
    expect(code).not.toContain('the-build-value')
})

test('true, false, 0 and 1 stay values, so a setting of false is not a truthy string', () => {
    const env = { ICONS_BUG: 'false', DISABLED_CCPWGL: '1' }
    expect(read_at_runtime('[import.meta.env.ICONS_BUG, import.meta.env.DISABLED_CCPWGL]', env)).toBe('[false, 1]')
})

test('a name that is not set, a public one and Vite\'s own keep their meaning', () => {
    const code = '[import.meta.env.UNSET, import.meta.env.PUBLIC_SENTRY_DSN, import.meta.env.PROD]'
    expect(read_at_runtime(code, { PUBLIC_SENTRY_DSN: 'x', PROD: 'x' })).toBe(code)
})
