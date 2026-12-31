import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'
import TrainingBring from '@components/blocks/TrainingBring.astro'
import { training_bring_every_role } from '../../../rust/fixtures/features/ships'

// The page's column (--max-col-width): a table wider than this scrolls sideways on every screen.
const COLUMN_REM = 72

test('all nine roles fit the page\'s column', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(TrainingBring, { props: { bring: training_bring_every_role } })
    const table = new DOMParser().parseFromString(html, 'text/html').querySelector('table')!
    const [, doctrine, roles, role] = table.getAttribute('style')!.match(/min-width: calc\((\d+)rem \+ (\d+) \* ([\d.]+)rem\)/)!

    expect(Number(roles)).toBe(9)
    expect(Number(doctrine) + Number(roles) * Number(role)).toBeLessThanOrEqual(COLUMN_REM)
})
