import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { check_fields_on_blur, submit_media } from '@helpers/media_upload'

// A stand-in for XMLHttpRequest: answers each request from `replies` by
// method and URL, and records what was sent.
type Reply = { status: number, body?: unknown } | 'network-error'
let replies: Record<string, Reply[]> = {}
let requests: { method: string, url: string, body: unknown }[] = []

class FakeXhr {
    method = ''
    url = ''
    status = 0
    responseText = ''
    upload: { onprogress: ((event: { loaded: number }) => void) | null } = { onprogress: null }
    onload: (() => void) | null = null
    onerror: (() => void) | null = null
    open(method: string, url: string) { this.method = method; this.url = url }
    setRequestHeader() {}
    send(body: unknown) {
        requests.push({ method: this.method, url: this.url, body })
        const reply = replies[`${this.method} ${this.url}`]?.shift() ?? { status: 500 }
        setTimeout(() => {
            if (reply === 'network-error') return this.onerror?.()
            if (body instanceof File) this.upload.onprogress?.({ loaded: body.size })
            this.status = reply.status
            this.responseText = reply.body === undefined ? 'not json' : JSON.stringify(reply.body)
            this.onload?.()
        })
    }
}

const MESSAGES = {
    'data-kind': 'screenshots',
    'data-done': '/media/submissions/',
    'data-no-files': 'Choose a file to send.',
    'data-file-type': 'Use PNG or JPEG.',
    'data-file-size': 'Too large.',
    'data-file-too-many': 'Up to 10.',
    'data-required': 'Fill this in.',
    'data-terms-needed': 'Tick this to send.',
    'data-starting': 'Starting…',
    'data-uploading': 'Uploading.',
    'data-upload-failed': 'The upload stopped.',
    'data-no-answer': 'No answer.',
    'data-check-not-started': 'Check not started.',
}

function make_form() {
    document.body.innerHTML = `
        <form id="media-submit" ${Object.entries(MESSAGES).map(([k, v]) => `${k}="${v}"`).join(' ')}>
            <div class="manage-field"><label for="f">Files</label><input id="f" name="files" type="file" multiple required /></div>
            <div class="manage-field"><label for="c">Caption</label><input id="c" name="caption" required /></div>
            <div><label><input id="t" type="checkbox" name="accept_terms" required /> Terms</label></div>
            <p id="media-submit-status"></p>
            <progress id="media-submit-progress" hidden></progress>
            <button type="submit">Send</button>
        </form>`
    return document.querySelector<HTMLFormElement>('#media-submit')!
}

function choose(input: HTMLInputElement, files: File[]) {
    Object.defineProperty(input, 'files', { value: files, configurable: true })
}

const shot = (name = 'a.png', type = 'image/png', bytes = 4) => new File([new Uint8Array(bytes)], name, { type })
const status_text = () => document.querySelector('#media-submit-status')!.textContent
const error_of = (id: string) => document.querySelector(`#${id}`)!.closest('.manage-field, div')!.querySelector<HTMLElement>('.manage-field__error')
const settle = () => new Promise((resolve) => setTimeout(resolve, 5))
const TARGET = { key: 'k', url: 'https://bucket/k', content_type: 'image/png', size: 4 }

beforeEach(() => {
    replies = {}
    requests = []
    vi.stubGlobal('XMLHttpRequest', FakeXhr)
    vi.spyOn(window.location, 'assign').mockImplementation(() => {})
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    window.onbeforeunload = null
})

describe('media form checks on blur', () => {
    test('an empty required field says so under the field, and clears once filled', () => {
        const form = make_form()
        check_fields_on_blur(form)
        const caption = form.querySelector<HTMLInputElement>('#c')!
        caption.dispatchEvent(new Event('blur'))
        expect(error_of('c')?.textContent).toBe('Fill this in.')
        expect(caption.getAttribute('aria-invalid')).toBe('true')
        caption.value = 'Rifters'
        caption.dispatchEvent(new Event('change'))
        expect(error_of('c')?.hidden).toBe(true)
        expect(caption.getAttribute('aria-invalid')).toBe('false')
    })

    test('a wrong file type is caught when the files are chosen', () => {
        const form = make_form()
        check_fields_on_blur(form)
        const files = form.querySelector<HTMLInputElement>('#f')!
        choose(files, [shot('a.gif', 'image/gif')])
        files.dispatchEvent(new Event('change'))
        expect(error_of('f')?.textContent).toBe('Use PNG or JPEG.')
        choose(files, Array(11).fill(shot()))
        files.dispatchEvent(new Event('change'))
        expect(error_of('f')?.textContent).toBe('Up to 10.')
        choose(files, [shot('a.png', 'image/png', 31 * 1024 ** 2)])
        files.dispatchEvent(new Event('change'))
        expect(error_of('f')?.textContent).toBe('Too large.')
        choose(files, [])
        files.dispatchEvent(new Event('change'))
        expect(error_of('f')?.textContent).toBe('Choose a file to send.')
    })

    test('the terms box asks to be ticked', () => {
        const form = make_form()
        check_fields_on_blur(form)
        const terms = form.querySelector<HTMLInputElement>('#t')!
        terms.dispatchEvent(new Event('change'))
        expect(form.querySelector('.manage-field__error:last-of-type')?.textContent).toBe('Tick this to send.')
    })
})

describe('submit_media', () => {
    test('creates, uploads each file with progress, says uploaded, then goes to my submissions', async () => {
        const form = make_form()
        choose(form.querySelector<HTMLInputElement>('#f')!, [shot()])
        replies['POST /api/media'] = [{ status: 201, body: { id: 7, uploads: [TARGET] } }, { status: 200, body: {} }]
        replies['PUT https://bucket/k'] = [{ status: 200 }]
        await submit_media(form)
        expect(requests.map((r) => r.method)).toEqual(['POST', 'PUT', 'POST'])
        expect(JSON.parse(requests[2].body as string)).toEqual({ action: 'uploaded', id: 7 })
        expect(form.querySelector<HTMLProgressElement>('#media-submit-progress')!.value).toBe(100)
        expect(window.location.assign).toHaveBeenCalledWith('/media/submissions/')
        expect(window.onbeforeunload).toBeNull()
    })

    test('a retry after a dropped upload reuses the submission and sends only what failed', async () => {
        const form = make_form()
        choose(form.querySelector<HTMLInputElement>('#f')!, [shot()])
        replies['POST /api/media'] = [{ status: 201, body: { id: 7, uploads: [TARGET] } }, { status: 200, body: {} }]
        replies['PUT https://bucket/k'] = ['network-error', { status: 200 }]
        await submit_media(form)
        expect(status_text()).toBe('The upload stopped.')
        expect(form.querySelector('button')!.disabled).toBe(false)
        await submit_media(form)
        expect(requests.filter((r) => r.method === 'POST' && JSON.parse(r.body as string).action === 'create')).toHaveLength(1)
        expect(window.location.assign).toHaveBeenCalled()
    })

    test('the API refusal is shown as it comes, and the button comes back', async () => {
        const form = make_form()
        choose(form.querySelector<HTMLInputElement>('#f')!, [shot()])
        replies['POST /api/media'] = [{ status: 429, body: { detail: 'Five a day.' } }]
        await submit_media(form)
        expect(status_text()).toBe('Five a day.')
        expect(form.querySelector('button')!.disabled).toBe(false)
    })

    test('no answer from the site, or a check that did not start, says so', async () => {
        const form = make_form()
        choose(form.querySelector<HTMLInputElement>('#f')!, [shot()])
        replies['POST /api/media'] = [{ status: 502 }]
        await submit_media(form)
        expect(status_text()).toBe('No answer.')
        replies['POST /api/media'] = ['network-error']
        await submit_media(form)
        expect(status_text()).toBe('No answer.')

        replies['POST /api/media'] = [{ status: 201, body: { id: 8, uploads: [TARGET] } }, { status: 500 }]
        replies['PUT https://bucket/k'] = [{ status: 200 }]
        await submit_media(form)
        expect(status_text()).toBe('Check not started.')
    })

    test('wrong or missing files are refused before anything is sent', async () => {
        const form = make_form()
        const input = form.querySelector<HTMLInputElement>('#f')!
        choose(input, [])
        await submit_media(form)
        expect(status_text()).toBe('Choose a file to send.')
        choose(input, [shot('a.gif', 'image/gif')])
        await submit_media(form)
        expect(status_text()).toBe('Use PNG or JPEG.')
        choose(input, Array(11).fill(shot()))
        await submit_media(form)
        expect(status_text()).toBe('Up to 10.')
        choose(input, [shot('a.png', 'image/png', 31 * 1024 ** 2)])
        await submit_media(form)
        expect(status_text()).toBe('Too large.')
        expect(requests).toHaveLength(0)
        await settle()
    })
})
