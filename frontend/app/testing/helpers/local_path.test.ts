// @vitest-environment node
import { describe, expect, test } from 'vitest'
import { local_path } from '@helpers/local_path'
import { safe_onboarding_return_path } from '@helpers/onboarding/srpRedirect'

const SITE = 'https://my.minmatar.org'

/** What a browser makes of the result: a path of this site, with nothing that ends a script string or an attribute. */
function expect_site_path(result: string, raw: string) {
    const label = JSON.stringify(raw.slice(0, 60))

    expect(result.startsWith('/'), label).toBe(true)
    expect(result.startsWith('//'), label).toBe(false)
    expect(result, label).not.toMatch(/[<>"\\\u0000-\u001f\u007f]/)
    expect(new URL(result, SITE).origin, label).toBe(SITE)
    expect(new URL(result, `${SITE}/redirect`).origin, label).toBe(SITE)
    // A second pass changes nothing.
    expect(local_path(result), label).toBe(result)
}

describe('local_path', () => {
    test('keeps a path on this site, with its query and hash', () => {
        expect(local_path('/')).toBe('/')
        expect(local_path('/posts/new')).toBe('/posts/new')
        expect(local_path('/es/posts/new')).toBe('/es/posts/new')
        expect(local_path('/alliance/corporations/list/?tab=members#roster')).toBe('/alliance/corporations/list/?tab=members#roster')
    })

    test('nothing to go to is the fallback', () => {
        expect(local_path(null)).toBe('/')
        expect(local_path(undefined)).toBe('/')
        expect(local_path('')).toBe('/')
        expect(local_path('   ')).toBe('/')
        expect(local_path('', '/account/')).toBe('/account/')
    })

    test('a value that is not text is the fallback', () => {
        for (const raw of [123, true, {}, ['/posts'], { toString: () => '/posts' }] as any[])
            expect(local_path(raw)).toBe('/')
    })

    test.each([
        'javascript:alert(1)',
        'JaVaScRiPt:alert(1)',
        ' javascript:alert(1)',
        // A browser drops tabs, line breaks and leading control characters before it reads the scheme.
        'java\tscript:alert(1)',
        'java\nscript:alert(1)',
        '\u0000javascript:alert(1)',
        '\u001fjavascript:alert(1)',
        'vbscript:msgbox(1)',
        'data:text/html,<script>alert(1)</script>',
        'blob:https://evil.example/x',
        'file:///etc/passwd',
        'https://evil.example/posts/new',
        'HTTP://evil.example/',
        'https:evil.example',
        'https:/evil.example',
        'https:\\\\evil.example',
    ])('a scheme is refused: %j', (raw) => {
        expect(local_path(raw)).toBe('/')
        expect(local_path(raw, '/account/')).toBe('/account/')
    })

    test.each([
        '//evil.example/x',
        '///evil.example',
        '\\\\evil.example',
        '\\/evil.example',
        '/\\evil.example/x',
        '/\\/evil.example',
        '/\\\\evil.example',
        // A browser drops tabs and line breaks before it reads a URL.
        '/\t/evil.example',
        '/\n/evil.example',
        '/\r\n/evil.example',
        '/\t\\evil.example',
        ' //evil.example',
        '\t//evil.example',
        '\u0000//evil.example',
        // "." and ".." are resolved away, encoded or not, and leave "//host".
        '/.//evil.example',
        '/x/..//evil.example',
        '/../..//evil.example',
        '/%2e%2e//evil.example',
        '/.%2E//evil.example',
        '/%2e//evil.example',
        // Not a URL at all: an unclosed IPv6 host.
        '//[',
    ])('a path a browser reads as another host is refused: %j', (raw) => {
        expect(local_path(raw)).toBe('/')
        expect(local_path(raw, '/account/')).toBe('/account/')
    })

    test.each([
        'posts/new',
        '../posts/new',
        './posts',
        'evil.example/posts',
        '%2Fposts',
        '%2F%2Fevil.example',
        // Look-alikes of "/" are not a slash.
        '\uff0f\uff0fevil.example',
        '\u2215\u2215evil.example',
        '.',
        '..',
        '?route=/posts',
        '#x',
    ])('a relative path is refused, it would resolve against the redirect page: %j', (raw) => {
        expect(local_path(raw)).toBe('/')
    })

    test.each([
        // The page may send the browser to itself: a loop that stays on this site.
        '/redirect?route=//evil.example',
        '/auth/logout?redirect=https://evil.example',
        '/account/?next=//evil.example',
        // A browser does not decode percent-escapes before it reads a URL, so these are plain paths.
        '/%2F/evil.example',
        '/%2f%2fevil.example',
        '/%5Cevil.example',
        '/%252F%252Fevil.example',
        '/%09/evil.example',
        // After the first slash, a scheme or a host is part of the path, the query or the hash.
        '/javascript:alert(1)',
        '/https://evil.example',
        '/?//evil.example',
        '/#//evil.example',
    ])('another site inside a path, query or hash stays on this site: %j', (raw) => {
        expect(local_path(raw)).toBe(raw)
        expect_site_path(local_path(raw), raw)
    })

    test('markup comes back URL-encoded, so it cannot close a script block or an attribute', () => {
        const path = local_path('/x</SCRIPT><script>alert(1)</script>?a="b"#<i>')

        expect(path.startsWith('/x%3C/SCRIPT%3E')).toBe(true)
        expect_site_path(path, 'markup')

        for (const raw of ['/a</script >', '/a?b=</ScRiPt>', '/a#</script\n>', '/a?b=<!--', '/a#-->', '/a?b="c"', "/a'b", '/a`${b}`']) {
            expect(local_path(raw), raw).not.toMatch(/[<>"]/)
            expect_site_path(local_path(raw), raw)
        }
    })

    test('whatever goes in, a path of this site comes out', () => {
        const hostile = [
            '/x";alert(1);//',
            '/x\\";alert(1);//',
            '/x\\',
            '/x?a=\\evil.example',
            '/a\u0000b',
            '/a\tb',
            '/a\u007fb',
            // Line separators, which end a line in older JavaScript, and text-direction marks.
            '/a\u2028b',
            '/a\u2029b',
            '/a\u202eb',
            '/a\u200bb',
            '/\uff0fevil.example',
            '/\u2215evil.example',
            '/é/ü?ñ=ö#ß',
            '/\ud800',
            '/%',
            '/%zz',
            '/%00',
            '/a b/ c?d e#f g',
            '/' + 'a'.repeat(100_000),
            '/' + '%'.repeat(10_000),
            '/' + '<'.repeat(5_000),
            '/' + '../'.repeat(5_000) + '/evil.example',
        ]

        for (const raw of hostile) expect_site_path(local_path(raw), raw)
    })
})

describe('safe_onboarding_return_path', () => {
    test('keeps a path on this site, trimmed', () => {
        expect(safe_onboarding_return_path('/ships/srp/', '/x/')).toBe('/ships/srp/')
        expect(safe_onboarding_return_path('  /industry/orders/?tab=mine#top \n', '/x/')).toBe('/industry/orders/?tab=mine#top')
    })

    test.each([
        null,
        '',
        '   ',
        'ships/srp/',
        // A parent step, anywhere in the value.
        '/ships/../account/',
        '/ships/..',
        '../ships',
        '/a/..%2f',
        '//evil.example/',
        '  //evil.example  ',
        '/\\evil.example/',
        '/\t/evil.example',
        '/.//evil.example',
        'https://evil.example/',
        'javascript:alert(1)',
    ])('nothing, a parent step or another site is the fallback: %j', (raw) => {
        expect(safe_onboarding_return_path(raw, '/ships/srp/')).toBe('/ships/srp/')
    })

    test('markup comes back URL-encoded', () => {
        for (const raw of ['/x</SCRIPT>', '/x?a="b"', '/x#<i>'])
            expect_site_path(safe_onboarding_return_path(raw, '/ships/srp/'), raw)
    })
})
