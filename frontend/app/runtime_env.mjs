/**
 * Settings the server reads when it starts, not when it is built.
 *
 * Since Astro 6 a build writes the value of every `import.meta.env.NAME` into the server's files. A
 * secret would then sit in the image, and a changed setting would need a new build. This keeps what
 * the site was written for (Astro 5): a name set in the build's environment becomes
 * `process.env.NAME`, except that `true`, `false`, `0` and `1` are written as those values.
 *
 * Browser code is left alone: it has no `process`, and must never get these.
 */
const NAME = /\bimport\.meta\.env\.([A-Za-z_$][\w$]*)/g
const VITE_NAMES = new Set(['MODE', 'BASE_URL', 'PROD', 'DEV', 'SSR', 'SITE', 'ASSETS_PREFIX'])
const LITERALS = new Set(['true', 'false', '0', '1'])

/** `code` with the names set in `env` read from `process.env` when it runs. */
export function read_at_runtime(code, env = process.env) {
    return code.replace(NAME, (found, name) => {
        if (VITE_NAMES.has(name) || name.startsWith('PUBLIC_') || env[name] === undefined) return found
        return LITERALS.has(env[name]) ? env[name] : `process.env.${name}`
    })
}

/** @returns {import('vite').Plugin} */
export function runtime_env() {
    return {
        name: 'fl33t:runtime-env',
        apply: 'build',
        transform(code, id) {
            if (this.environment.config.consumer === 'client' || !code.includes('import.meta.env.')) return
            if (/\.(html?|json|css)$/.test(id)) return
            // Each name is replaced on its own line, so the source map still holds.
            return { code: read_at_runtime(code), map: null }
        },
    }
}
