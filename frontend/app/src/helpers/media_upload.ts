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

/** Runs the whole submission for the page's form; reports in its status line. */
export async function submit_media(form: HTMLFormElement) {
    const status = form.querySelector<HTMLElement>('#media-submit-status')
    const progress = form.querySelector<HTMLProgressElement>('#media-submit-progress')
    const button = form.querySelector<HTMLButtonElement>('button[type="submit"]')
    const input = form.querySelector<HTMLInputElement>('input[type="file"]')
    const say = (message: string) => { if (status) status.textContent = message }

    const files = Array.from(input?.files ?? [])
    const kind = form.dataset.kind ?? 'video'
    if (!files.length) return say(form.dataset.noFiles ?? 'Choose a file to send.')

    if (button) button.disabled = true
    say(form.dataset.starting ?? 'Starting…')

    const created = await post_json('/api/media', {
        action: 'create',
        submission: submission_body(kind, new FormData(form), files),
    })
    if (created.status !== 201 || !created.body?.uploads) {
        if (button) button.disabled = false
        return say(created.body?.detail ?? 'The site didn’t answer. Try again.')
    }

    const targets: UploadTarget[] = created.body.uploads
    const sizes = files.map((file) => file.size)
    const sent = files.map(() => 0)
    if (progress) { progress.hidden = false; progress.value = 0 }
    say(form.dataset.uploading ?? 'Uploading…')

    for (const [index, file] of files.entries()) {
        const ok = await put_file(targets[index], file, (bytes) => {
            sent[index] = bytes
            if (progress) progress.value = overall_percent(sent, sizes)
        })
        if (!ok) {
            if (button) button.disabled = false
            return say(form.dataset.uploadFailed ?? 'The upload stopped. Send it again.')
        }
        sent[index] = file.size
    }

    const done = await post_json('/api/media', { action: 'uploaded', id: created.body.id })
    if (done.status !== 200) {
        if (button) button.disabled = false
        return say(done.body?.detail ?? 'The upload finished but the check didn’t start. Try again.')
    }
    window.location.assign(form.dataset.done ?? '/media/submissions/')
}
