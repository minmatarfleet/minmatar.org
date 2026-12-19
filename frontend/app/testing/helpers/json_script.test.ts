import { describe, expect, test } from 'vitest'
import { json_for_script } from '@helpers/json_script'

describe('json_for_script', () => {
    test('a value holding </script> cannot end the script element', () => {
        const out = json_for_script({ name: '</script><img src=x onerror=alert(1)>', note: 'a & b' })
        expect(out).not.toMatch(/[<>&]/)
        expect(JSON.parse(out)).toEqual({ name: '</script><img src=x onerror=alert(1)>', note: 'a & b' })
    })

    test('line and paragraph separators are escaped and read back unchanged', () => {
        const value = { text: 'a\u2028b\u2029c' }
        const out = json_for_script(value)
        expect(out).not.toMatch(/[\u2028\u2029]/)
        expect(JSON.parse(out)).toEqual(value)
    })

    test('undefined becomes null rather than breaking the script', () => {
        expect(json_for_script(undefined)).toBe('null')
    })
})
