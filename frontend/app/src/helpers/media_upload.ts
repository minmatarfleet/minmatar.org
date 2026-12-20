/**
 * The media submit page's uploader (src/pages/media/submit.astro).
 *
 * 1. POST /api/media {action: 'create'}: the site starts the submission and
 *    answers one signed upload link per file.
 * 2. PUT each file to its link, straight to the private bucket, with progress.
 * 3. POST /api/media {action: 'uploaded'}: the spec check starts.
 *
 * Uses XMLHttpRequest for upload progress (fetch has none).
 */

export interface UploadTarget {
    key:          string;
    url:          string;
    content_type: string;
    size:         number;
}

export interface MediaFileMeta {
    content_type: string;
    size:         number;
    alt_text:     string;
}

/** The files' upload metadata, with alt text taken one line per image. */
export function file_meta(files: File[], alt_text: string): MediaFileMeta[] {
    const lines = alt_text.split('\n').map((line) => line.trim())
    return files.map((file, index) => ({
        content_type: file.type || 'application/octet-stream',
        size: file.size,
        alt_text: lines[index] ?? '',
    }))
}

/** The submission body the API takes, from the form's fields. */
export function submission_body(kind: string, form: FormData, files: File[]) {
    const text = (name: string) => String(form.get(name) ?? '').trim()
    return {
        kind: kind,
        files: file_meta(files, text('alt_text')),
        title: text('title'),
        summary: text('summary'),
        caption: text('caption'),
        chapters: text('chapters'),
        credit_name: text('credit_name'),
        original_link: text('original_link'),
        music: text('music') || 'none',
        music_source: text('music_source'),
        ai_generated: form.get('ai_generated') !== null,
        accept_terms: form.get('accept_terms') !== null,
    }
}

/** Overall percent sent, from bytes sent so far across every file. */
export function overall_percent(sent: number[], sizes: number[]) {
    const total = sizes.reduce((sum, size) => sum + size, 0)
    if (!total) return 0
    const done = sent.reduce((sum, bytes) => sum + bytes, 0)
    return Math.min(100, Math.floor((done / total) * 100))
}

function post_json(url: string, body: unknown): Promise<{ status: number, body: any }> {
    return new Promise((resolve) => {
        const request = new XMLHttpRequest()
        request.open('POST', url)
        request.setRequestHeader('Content-Type', 'application/json')
        request.onload = () => {
            let parsed: any = null
            try { parsed = JSON.parse(request.responseText) } catch (_) { parsed = null }
            resolve({ status: request.status, body: parsed })
        }
        request.onerror = () => resolve({ status: 0, body: null })
        request.send(JSON.stringify(body))
    })
}

function put_file(target: UploadTarget, file: File, on_progress: (bytes: number) => void): Promise<boolean> {
    return new Promise((resolve) => {
        const request = new XMLHttpRequest()
        request.open('PUT', target.url)
        request.setRequestHeader('Content-Type', target.content_type)
        request.upload.onprogress = (event) => on_progress(event.loaded)
        request.onload = () => resolve(request.status >= 200 && request.status < 300)
        request.onerror = () => resolve(false)
        request.send(file)
    })
}

/** The default spec's limits (backend/publishing/specs.py). The server checks
 * again with the live spec; these catch a wrong file before it is sent. */
export const FILE_LIMITS = {
    video:       { types: ['video/mp4', 'video/quicktime'], max_bytes: 5 * 1024 ** 3, max_files: 1 },
    clip:        { types: ['video/mp4', 'video/quicktime'], max_bytes: 500 * 1024 ** 2, max_files: 1 },
    // A Short goes to Instagram Reels too, which takes 300 MB at most.
    short:       { types: ['video/mp4', 'video/quicktime'], max_bytes: 300 * 1024 ** 2, max_files: 1 },
    screenshots: { types: ['image/png', 'image/jpeg'], max_bytes: 30 * 1024 ** 2, max_files: 10 },
} as const

export type FileProblem = '' | 'none' | 'too_many' | 'type' | 'size'

/** What is wrong with the chosen files, if anything. */
export function file_problem(kind: string, files: { type: string, size: number }[]): FileProblem {
    const limits = kind === 'screenshots' ? FILE_LIMITS.screenshots
        : kind === 'clip' ? FILE_LIMITS.clip
        : kind === 'short' ? FILE_LIMITS.short
        : FILE_LIMITS.video
    if (!files.length) return 'none'
    if (files.length > limits.max_files) return 'too_many'
    if (files.some((file) => !(limits.types as readonly string[]).includes(file.type))) return 'type'
    if (files.some((file) => file.size > limits.max_bytes)) return 'size'
    return ''
}

function show_field_error(field: HTMLInputElement | HTMLTextAreaElement, message: string) {
    const holder = field.closest('.manage-field') ?? field.closest('label')?.parentElement
    if (!holder) return
    let error = holder.querySelector<HTMLElement>(':scope > .manage-field__error')
    if (!error) {
        error = document.createElement('span')
        error.className = 'manage-field__error'
        error.setAttribute('role', 'alert')
        holder.append(error)
    }
    error.textContent = message
    error.hidden = !message
    field.setAttribute('aria-invalid', message ? 'true' : 'false')
}

/** Checks each field when the pilot leaves it (or picks files), with the
 * message under the field; the messages come from the form's data-* set. */
export function check_fields_on_blur(form: HTMLFormElement) {
    const messages = form.dataset
    const check = (field: HTMLInputElement | HTMLTextAreaElement) => {
        let message = ''
        if (field instanceof HTMLInputElement && field.type === 'file') {
            const problem = file_problem(form.dataset.kind ?? 'video', Array.from(field.files ?? []))
            message = problem === 'too_many' ? messages.fileTooMany ?? ''
                : problem === 'type' ? messages.fileType ?? ''
                : problem === 'size' ? messages.fileSize ?? ''
                : problem === 'none' ? messages.noFiles ?? ''
                : ''
            field.setCustomValidity(message)
        } else if (field instanceof HTMLInputElement && field.type === 'checkbox') {
            message = field.required && !field.checked ? messages.termsNeeded ?? '' : ''
        } else if (!field.checkValidity()) {
            message = field.validity.valueMissing ? messages.required ?? field.validationMessage : field.validationMessage
        }
        show_field_error(field, message)
    }
    form.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('input:not([type="hidden"]), textarea').forEach((field) => {
        field.addEventListener('blur', () => check(field))
        field.addEventListener('change', () => { if (field.getAttribute('aria-invalid') === 'true' || field.type === 'file' || field.type === 'checkbox') check(field) })
    })
}

/** What a page's earlier attempt got done, so a retry doesn't start again. */
export interface UploadState {
    id:       number;
    targets:  UploadTarget[];
    done:     boolean[];
    /** The files and fields the links were made for. */
    signature: string;
}

/** Changes whenever a file or a field changes, so a retry with other files
 * or edited details starts a new submission (its links are signed for the
 * old files' sizes and types). */
export function upload_signature(files: { name: string, size: number, type: string, lastModified?: number }[], fields: [string, unknown][]) {
    return JSON.stringify([
        files.map((file) => [file.name, file.size, file.type, file.lastModified ?? 0]),
        fields.filter(([, value]) => typeof value === 'string'),
    ])
}

const attempts = new WeakMap<HTMLFormElement, UploadState>()

/** The files a retry still has to send: those not marked done. */
export function files_to_send(state: UploadState) {
    return state.done.map((done, index) => done ? -1 : index).filter((index) => index >= 0)
}

/**
 * Runs the submission for the page's form; reports in its status line.
 * A retry after a failed upload reuses the same submission and its links
 * (valid an hour), sending only the files that didn't finish, so it costs
 * no second daily send.
 */
export async function submit_media(form: HTMLFormElement) {
    const status = form.querySelector<HTMLElement>('#media-submit-status')
    const progress = form.querySelector<HTMLProgressElement>('#media-submit-progress')
    const button = form.querySelector<HTMLButtonElement>('button[type="submit"]')
    const input = form.querySelector<HTMLInputElement>('input[type="file"]')
    const say = (message: string) => { if (status) status.textContent = message }
    const stop = (message: string) => {
        if (button) button.disabled = false
        window.onbeforeunload = null
        say(message)
    }

    const files = Array.from(input?.files ?? [])
    const kind = form.dataset.kind ?? 'video'
    const problem = file_problem(kind, files)
    if (problem === 'none') return say(form.dataset.noFiles ?? '')
    if (problem) return say((problem === 'too_many' ? form.dataset.fileTooMany : problem === 'type' ? form.dataset.fileType : form.dataset.fileSize) ?? '')

    if (button) button.disabled = true
    // Leaving the page would stop the upload.
    window.onbeforeunload = (event) => { event.preventDefault() }

    let state = attempts.get(form)
    const signature = upload_signature(files, Array.from(new FormData(form).entries()))
    if (state && state.signature !== signature) state = undefined
    if (!state) {
        say(form.dataset.starting ?? '')
        const created = await post_json('/api/media', {
            action: 'create',
            submission: submission_body(kind, new FormData(form), files),
        })
        if (created.status !== 201 || !created.body?.uploads)
            return stop(created.body?.detail ?? form.dataset.noAnswer ?? '')
        state = { id: created.body.id, targets: created.body.uploads, done: files.map(() => false), signature }
        attempts.set(form, state)
    }

    const sizes = files.map((file) => file.size)
    const sent = files.map((file, index) => state.done[index] ? file.size : 0)
    if (progress) { progress.hidden = false; progress.value = overall_percent(sent, sizes) }
    say(form.dataset.uploading ?? '')

    for (const index of files_to_send(state)) {
        const ok = await put_file(state.targets[index], files[index], (bytes) => {
            sent[index] = bytes
            if (progress) progress.value = overall_percent(sent, sizes)
        })
        if (!ok) return stop(form.dataset.uploadFailed ?? '')
        sent[index] = files[index].size
        state.done[index] = true
    }

    const done = await post_json('/api/media', { action: 'uploaded', id: state.id })
    if (done.status !== 200)
        return stop(done.body?.detail ?? form.dataset.checkNotStarted ?? '')
    window.onbeforeunload = null
    attempts.delete(form)
    window.location.assign(form.dataset.done ?? '/media/submissions/')
}
