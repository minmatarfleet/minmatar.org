/**
 * Answers a pilot has typed but not sent, kept in their browser. One draft per
 * corporation, and the answers they last sent, which start the next form after
 * a no. Keyed by user, so two people sharing a browser never see each other's.
 */
export const application_drafts_key = (user_id: number) => `corporation_applications:${user_id}`

export interface ApplicationDraft {
    answers: Record<string, unknown>
    /** Required answers still missing. */
    left: number
}

/** Alpine members that read and write the drafts. Private windows can refuse storage: then nothing is kept. */
export function application_draft_members(user_id: number): string {
    const key = JSON.stringify(application_drafts_key(user_id))
    return `
        drafts_read() {
            try {
                const saved = JSON.parse(localStorage.getItem(${key}) ?? '{}');
                return { drafts: saved?.drafts ?? {}, last: saved?.last ?? null };
            } catch (error) {
                return { drafts: {}, last: null };
            }
        },
        drafts_write(saved) {
            try {
                localStorage.setItem(${key}, JSON.stringify(saved));
            } catch (error) {}
        },`
}
