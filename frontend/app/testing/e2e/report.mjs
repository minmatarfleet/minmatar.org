// Output helpers for run.mjs and harness.mjs, kept apart so vitest can test
// them without a stack (testing/tooling/e2e_report.test.ts).

/**
 * Problems with repeats folded: lines that differ only in their numbers
 * (ports, ids, counts) print once, with how many there were.
 */
export function collapse(problems) {
    const groups = new Map()
    for (const problem of problems) {
        const key = problem.replace(/\d+/g, '#')
        const group = groups.get(key)
        if (group) group.count += 1
        else groups.set(key, { first: problem, count: 1 })
    }
    return [...groups.values()].map(({ first, count }) => (count > 1 ? `${first} (×${count})` : first))
}

const words = (text) => new Set(text.toLowerCase().split(/[^a-z0-9@/]+/).filter((word) => word.length > 1))

/**
 * The test names most like a --grep pattern that matched nothing: names
 * containing it first, then by shared words, rarer words counting more.
 */
export function closest_names(pattern, names, limit = 5) {
    const wanted = words(pattern)
    const lower = pattern.toLowerCase()
    const name_words = names.map(words)
    const seen = new Map()
    for (const set of name_words) for (const word of set) seen.set(word, (seen.get(word) ?? 0) + 1)
    return names
        .map((name, i) => {
            let score = 0
            for (const word of name_words[i]) if (wanted.has(word)) score += 1 / seen.get(word)
            if (name.toLowerCase().includes(lower)) score += 100
            return { name, score }
        })
        .filter(({ score }) => score > 0)
        .sort((a, b) => b.score - a.score || a.name.localeCompare(b.name))
        .slice(0, limit)
        .map(({ name }) => name)
}

/** What to check when a persona is refused a page. */
export function refused_hint(persona, personas_file) {
    if (!personas_file) return ''
    return ` - ${persona} lacks the gate this page checks (can(gates, '…') in the page); each persona's gates are in ${personas_file}`
}
