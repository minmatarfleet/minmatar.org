// Checks run.mjs makes before starting the stack, so a run fails in a second
// with the fix instead of minutes later with a stack trace.
//
// A native module (better-sqlite3, which reads the SDE) built for another
// Node version fails to load with "NODE_MODULE_VERSION". That happens after
// switching Node (nvm, a worktree using another checkout's node_modules).
// The fix is `npm rebuild <package>`, which run.mjs runs once by itself.

import { spawnSync } from 'node:child_process'
import { existsSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

/** Top-level packages in node_modules that ship a compiled .node binary. */
export function native_packages(app_dir) {
    const modules = join(app_dir, 'node_modules')
    if (!existsSync(modules)) return []
    return readdirSync(modules).filter((name) => existsSync(join(modules, name, 'build', 'Release')) && existsSync(join(modules, name, 'package.json')))
}

/**
 * The error loading `name`'s compiled binaries in this Node, or '' when they
 * load. Requiring the package isn't enough: better-sqlite3 opens its binary
 * only when a database is first opened.
 */
export function load_error(app_dir, name, node = process.execPath) {
    const release = join(app_dir, 'node_modules', name, 'build', 'Release')
    const binaries = readdirSync(release)
        .filter((file) => file.endsWith('.node'))
        .map((file) => join(release, file))
    // Each binary on its own: some (a SQLite extension) aren't Node modules
    // and never load, which says nothing about the Node version.
    const script = `const errors = []
for (const file of ${JSON.stringify(binaries)}) {
    try { require(file) } catch (error) { errors.push(error.message) }
}
if (errors.length) { console.error(errors.join('\\n')); process.exit(1) }`
    const done = spawnSync(node, ['-e', script], { cwd: app_dir, encoding: 'utf8' })
    return done.status === 0 ? '' : (done.stderr || done.stdout || 'failed to load').trim()
}

/** Whether a load error means the binary was built for another Node. */
export function is_abi_mismatch(error) {
    return /NODE_MODULE_VERSION|was compiled against a different Node\.js version/.test(error)
}

/**
 * Problems with native modules, after one `npm rebuild` of any built for
 * another Node. Empty when every native module loads.
 */
export function native_module_problems(app_dir, { rebuild = true, node = process.execPath } = {}) {
    const problems = []
    for (const name of native_packages(app_dir)) {
        let error = load_error(app_dir, name, node)
        if (error && is_abi_mismatch(error) && rebuild) {
            console.log(`e2e: ${name} was built for another Node version; running npm rebuild ${name}`)
            spawnSync('npm', ['rebuild', name], { cwd: app_dir, stdio: 'inherit' })
            error = load_error(app_dir, name, node)
        }
        if (error && is_abi_mismatch(error)) {
            problems.push(`${name} was built for another Node version than ${process.version}. Run \`npm rebuild ${name}\` in frontend/app with this Node.`)
        }
    }
    return problems
}
