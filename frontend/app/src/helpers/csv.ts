/**
 * One CSV cell. Text that starts with `=`, `+`, `-`, `@`, a tab or a carriage return is read as a formula by
 * spreadsheet programs, so such text gets a leading `'` (shown as nothing by Excel and Sheets). Numbers are
 * written as they are.
 */
export function csv_cell(value: string | number | null | undefined): string {
    let text = value == null ? '' : String(value)
    if (typeof value === 'string' && /^[=+\-@\t\r]/.test(text)) text = `'${text}`
    return /[",\n\r]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
}
