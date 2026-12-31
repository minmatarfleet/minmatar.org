import { expect, waitFor } from 'storybook/test'

export const HEADING_MUTED = 'rgba(255, 255, 255, 0.5)'
export const HEADING_SORTED = 'rgb(255, 255, 255)'

/** The site's one column heading: sentence case, semibold, muted or white when sorted. The test DOM has no stylesheet, so it is skipped there. */
export async function expect_table_heading_look(heading: HTMLElement, color: string) {
    if (typeof ResizeObserver === 'undefined') return
    await waitFor(() => expect(getComputedStyle(heading).color).toBe(color))
    const style = getComputedStyle(heading)
    await expect(style.textTransform).toBe('none')
    await expect(style.fontWeight).toBe('600')
    await expect(style.fontFamily).toContain('Montserrat')
}
