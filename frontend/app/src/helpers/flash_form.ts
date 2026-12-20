import type { Audience } from '@dtypes/api.minmatar.org'

/**
 * The line on the express link's confirmation page: it names the audience the fleet will ping, so a pilot who
 * opened the link from a bookmark or Discord sees who gets called before starting it. Null when the audience
 * isn't one of theirs, and the page keeps its general text.
 */
export function flash_confirm_text(template: string, audiences: Pick<Audience, 'id' | 'display_name'>[], audience_id: number): string | null {
    const audience = audiences.find(option => option.id === audience_id)
    return audience?.display_name ? template.replace('AUDIENCE', audience.display_name) : null
}
