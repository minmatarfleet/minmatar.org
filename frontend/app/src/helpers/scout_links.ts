import scout_links from '@json/scout-links.json'
import { link_code, with_link_code } from '@helpers/corporations/quiz'

const SCOUT_LINKS = scout_links as Record<string, string>

export function is_scout_link_target(target: string): boolean {
    return Object.prototype.hasOwnProperty.call(SCOUT_LINKS, target)
}

/**
 * Where a recruitment scout link (/go/<code>/<target>) lands. Unknown targets
 * go to the home page so a mistyped link still lands somewhere useful.
 * The quiz keeps the code, so that a result and an application can be counted
 * for the link they came from.
 */
export function scout_link_destination(target: string, code = ''): string {
    if (target === 'quiz') return with_link_code(SCOUT_LINKS.quiz, link_code(new URLSearchParams({ via: code })))
    return is_scout_link_target(target) ? SCOUT_LINKS[target] : '/'
}
