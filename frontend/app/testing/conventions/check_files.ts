// Checks a few source files against the convention rules, for the agent edit hook
// (scripts/agent_hooks.py post-edit). The full ratchet is conventions.test.ts; this
// is the same rules and baseline, one file at a time, so a violation is reported the
// moment it is written instead of at push time.
//
//   node_modules/.bin/jiti testing/conventions/check_files.ts src/components/blocks/Thing.astro
//
// Prints nothing and exits 0 when the files pass. Otherwise prints one block per
// broken rule (why, then the hits) and exits 1. Rules that need the whole tree
// (GLOBAL_RULES) are left to the full test.

import { existsSync, readFileSync } from 'node:fs'
import { isAbsolute, join, relative, sep } from 'node:path'

import { RULES } from './rules'
import { APP_ROOT, type SourceFile } from './scan'

type Baseline = Record<string, Record<string, number>>

/** Rules whose hits in one file depend on the rest of the tree. */
const GLOBAL_RULES = new Set(['unused_i18n_key'])
const SOURCE = /^src\/.*\.(astro|ts|js|mjs|scss|css)$/
const MAX_HITS = 5

export function check(files: SourceFile[], baseline: Baseline): string[] {
    const reports: string[] = []
    for (const file of files) {
        for (const r of RULES) {
            if (GLOBAL_RULES.has(r.id)) continue
            const hits = r.find(file)
            const allowed = r.kind === 'ratchet' ? (baseline[r.id]?.[file.path] ?? 0) : 0
            if (hits.length <= allowed) continue
            const listed = hits.slice(0, MAX_HITS).map((h) => `  ${file.path}:${h.line}  ${h.snippet}`)
            if (hits.length > MAX_HITS) listed.push(`  ... ${hits.length - MAX_HITS} more`)
            const count = allowed ? ` (${hits.length} hits, ${allowed} allowed)` : ''
            reports.push(`${r.id}${count}: ${r.why}\n${listed.join('\n')}`)
        }
    }
    return reports
}

function main(args: string[]): number {
    const files: SourceFile[] = []
    for (const arg of args) {
        const full = isAbsolute(arg) ? arg : join(process.cwd(), arg)
        const path = relative(APP_ROOT, full).split(sep).join('/')
        if (!SOURCE.test(path) || !existsSync(full)) continue
        files.push({ path, text: readFileSync(full, 'utf8') })
    }
    if (!files.length) return 0
    const baseline: Baseline = JSON.parse(readFileSync(join(APP_ROOT, 'testing/conventions/baseline.json'), 'utf8'))
    const reports = check(files, baseline)
    if (!reports.length) return 0
    console.log(reports.join('\n\n'))
    return 1
}

// Vitest imports check() from here; only the command line runs main().
if (!process.env.VITEST) process.exitCode = main(process.argv.slice(2))
