/**
 * JSON for the inside of a `<script>` element (`application/ld+json`, `application/json`).
 *
 * `JSON.stringify` leaves `<` alone, so a value holding `</script>` would end the element and let the rest
 * run as markup. `<`, `>` and `&` are written as `\u` escapes, which a JSON parser reads back as the same
 * characters; U+2028 and U+2029 are escaped as well, since older script engines treat them as line breaks.
 */
export function json_for_script(value: unknown): string {
    return (JSON.stringify(value) ?? 'null').replace(/[<>&\u2028\u2029]/g, (char) =>
        `\\u${char.charCodeAt(0).toString(16).padStart(4, '0')}`,
    )
}
