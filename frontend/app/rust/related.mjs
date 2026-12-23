// Which stories a change can affect: the changed story files, and those that
// import a changed file, directly or through other files. For
// `browser_test.mjs --changed`.

import { execFileSync } from 'node:child_process'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'

const SOURCE = /\.(astro|ts|mjs|js)$/
const IMPORT = /(?:\bfrom|\bimport|\bimport\()\s*['"]([^'"]+)['"]/g

// Files every story loads: with one of these changed, every story is related.
const SHARED = ['.storybook/', 'rust/public/', 'src/styles/', 'package-lock.json', 'rust/browser_test.mjs']

/** tsconfig.json's path aliases as [prefix, folder] pairs. */
function aliases(app_dir) {
    const text = readFileSync(join(app_dir, 'tsconfig.json'), 'utf8')
    return [...text.matchAll(/"(@[^"]*?)\/\*"\s*:\s*\[\s*"([^"]+?)\/\*"/g)]
        .map(([, alias, folder]) => [`${alias}/`, join(app_dir, folder)])
}

function sources(folder) {
    if (!existsSync(folder)) return []
    return readdirSync(folder, { recursive: true }).filter((name) => SOURCE.test(name)).map((name) => join(folder, name))
}

/**
 * The story files (relative to `app_dir`) that `changed` files, relative to
 * it too, can affect; or 'all'.
 */
export function related_stories(app_dir, changed) {
    if (changed.some((file) => SHARED.some((shared) => file.startsWith(shared)))) return 'all'
    const alias_list = aliases(app_dir)
    const files = [...sources(join(app_dir, 'src')), ...sources(join(app_dir, 'rust'))]
    const known = new Set(files)
    const importers = new Map()
    for (const file of files) {
        for (const [, name] of readFileSync(file, 'utf8').matchAll(IMPORT)) {
            const alias = alias_list.find(([prefix]) => name.startsWith(prefix))
            if (!alias && !name.startsWith('.')) continue
            const path = alias ? join(alias[1], name.slice(alias[0].length)) : resolve(dirname(file), name)
            // A JSON file or an image isn't a source, but can have changed.
            const target = ['', '.ts', '.mjs', '.js', '/index.ts'].map((end) => path + end).find((full) => known.has(full)) ?? path
            if (!importers.has(target)) importers.set(target, [])
            importers.get(target).push(file)
        }
    }
    const seen = new Set()
    const queue = changed.map((file) => join(app_dir, file))
    for (let file = queue.pop(); file; file = queue.pop()) {
        if (seen.has(file)) continue
        seen.add(file)
        queue.push(...(importers.get(file) ?? []))
    }
    return [...seen].map((file) => relative(app_dir, file)).filter((file) => /\.stories\.ts$/.test(file) && existsSync(join(app_dir, file))).sort()
}

/** Files under `app_dir` that differ from `base`, committed or not. */
export function changed_since(app_dir, base) {
    const git = (...args) => execFileSync('git', args, { cwd: app_dir, encoding: 'utf8' }).split('\n').filter(Boolean)
    const [fork] = git('merge-base', base, 'HEAD')
    return [...git('diff', '--name-only', '--relative', fork), ...git('ls-files', '--others', '--exclude-standard')]
}
