import { escape_html } from '@helpers/string'

export function formatChronicleText(text: string): string {
    const escaped = escape_html(text)

    return escaped.replace(/\*\*(.+?)\*\*/g, '<strong class="chronicle-mark">$1</strong>')
}

/**
 * "The one holding the fleet — led the defense": one line about a pilot, then
 * a few words on them as a sentence. Without the dash, the first sentence is the line.
 */
export function split_chronicle_description(text: string): { line: string; more: string } {
    const [, line, more] = text.match(/^(.+?) — (.+)$/s) ?? text.match(/^(.+?\.) (.+)$/s) ?? [text, text, '']
    return { line, more: more.replace(/^(\*\*)?(.)/, (_, mark = '', first) => mark + first.toUpperCase()) }
}
