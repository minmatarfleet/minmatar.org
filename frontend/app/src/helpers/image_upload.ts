/**
 * Screenshots on a fleet: the browser scales each to fit, makes it a JPEG
 * under the API's 5 MB, and sends it straight to the storage bucket.
 */
const IMAGE_MAX_SIDE = 2560
const IMAGE_MAX_BYTES = 5 * 1024 * 1024

/**
 * An `upload(file)` method for an Alpine scope whose `words` has
 * `image_failed` and `image_type`. `endpoint` answers a POST of {size} with
 * the signed link. A string, like the scopes it goes in.
 */
export const upload_method = (endpoint: string): string => `async upload(file) {
            const failed = () => new Error(this.words.image_failed)
            const bitmap = await createImageBitmap(file).catch(() => { throw new Error(this.words.image_type) })
            const scale = Math.min(1, ${IMAGE_MAX_SIDE} / Math.max(bitmap.width, bitmap.height))
            const canvas = document.createElement('canvas')
            canvas.width = Math.round(bitmap.width * scale)
            canvas.height = Math.round(bitmap.height * scale)
            canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height)
            let jpeg = null
            for (const quality of [0.88, 0.75, 0.6]) {
                jpeg = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality))
                if (jpeg && jpeg.size <= ${IMAGE_MAX_BYTES}) break
            }
            if (!jpeg) throw failed()
            const answer = await fetch(${JSON.stringify(endpoint)}, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ size: jpeg.size }),
            }).catch(() => { throw failed() })
            const link = await answer.json().catch(() => ({}))
            if (!answer.ok) throw new Error(link.detail || this.words.image_failed)
            const sent = await fetch(link.url, { method: 'PUT', headers: { 'Content-Type': link.content_type }, body: jpeg }).catch(() => { throw failed() })
            if (!sent.ok) throw failed()
            return { id: link.id, url: URL.createObjectURL(jpeg) }
        },`
