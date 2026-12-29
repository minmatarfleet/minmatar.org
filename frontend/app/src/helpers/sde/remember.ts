/**
 * Keep a lookup's answers for the life of the process. The SDE file is opened
 * once and never changes under a running site, and these lookups scan whole
 * tables on the thread that serves every page, so a fitting asks each only once.
 */

/** Names can come from a pasted fit, so the oldest answer goes when it is full. */
const LIMIT = 5000

/** A lookup that throws is asked again. Objects are copied: callers fill them in. */
export function remember<Key extends string | number, Answer>(
    lookup:(key:Key) => Promise<Answer>,
    limit = LIMIT,
):(key:Key) => Promise<Answer> {
    const answers = new Map<Key, Answer>()
    return async (key) => {
        if (!answers.has(key)) {
            const answer = await lookup(key)
            if (answers.size >= limit)
                answers.delete(answers.keys().next().value as Key)
            answers.set(key, answer)
        }
        return structuredClone(answers.get(key) as Answer)
    }
}
