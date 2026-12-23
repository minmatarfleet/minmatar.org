/** Filling numbers and names into translated sentences. */
import { number_thousand_separator } from '@helpers/numbers'

type Translate = (key: any) => string

/** "Restock {what}." with `what` filled in. */
export const fill = (template: string, values: Record<string, string | number>) =>
    Object.entries(values).reduce((text, [key, value]) => text.replaceAll(`{${key}}`, String(value)), template)

/** `<key>_one` or `<key>`, with the count filled in. */
export function counted(t: Translate, key: string, count: number, values: Record<string, string | number> = {}): string {
    return fill(t(count === 1 ? `${key}_one` : key), { ...values, count: number_thousand_separator(count) })
}
