// @vitest-environment node
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, test } from 'vitest'

// Hand-written breadcrumb trails start at the section their URL lives in (#3416):
// /industry/orders/ starts at Industry, /market/buyback/ at Market.
const PAGES = join(__dirname, '../../src/pages')

function astro_files(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
        const path = join(dir, name)
        if (statSync(path).isDirectory()) return astro_files(path)
        return path.endsWith('.astro') ? [path] : []
    })
}

const ROOTS = { industry: 'industry.page_title', market: 'market.page_title' } as const

describe('breadcrumb roots match the URL tree', () => {
    for (const [section, title_key] of Object.entries(ROOTS)) {
        const files = astro_files(join(PAGES, section)).filter((file) => readFileSync(file, 'utf8').includes('const breadcrumbs = ['))

        test.each(files.map((file) => [relative(PAGES, file), file]))(`%s starts at /${section}/`, (_name, file) => {
            const source = readFileSync(file, 'utf8')
            const first = source.split('const breadcrumbs = [')[1].split('\n').find((line) => line.trim().startsWith('{'))
            expect(first).toContain(`t('${title_key}')`)
            expect(first).toMatch(new RegExp(`accumulated_path: (translatePath\\()?'/${section}/'`))
        })
    }
})
