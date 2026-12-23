// Replays the failed stories once, one at a time. Returns every result, with
// a replayed story's second result in place of its first.
export async function replay_failed(results, play) {
    const failed = results.filter((result) => result.status !== 'ok')
    if (!failed.length) return results
    console.log(`\nReplaying ${failed.length} failed stories alone:`)
    return [
        ...results.filter((result) => result.status === 'ok'),
        ...(await play(failed.map((result) => result.story))),
    ]
}
