const test = require('node:test')
const assert = require('node:assert/strict')
const { ClipboardWatch, detect_paste } = require('../src/main/clipboard_watch')

const DSCAN = '587\tRifter\tRifter\t1,204 km\n670\tCapsule\tCapsule\t-\n2203\tAcolyte I\tAcolyte I\t12 km\r\n'
const LOCAL = 'Kesra Lund\nJo Smith\nkesra lund\nA.B. O\'Neil\n'

test('detect_paste: same rules as the backend, a d-scan or Local', () => {
    assert.deepEqual(detect_paste(DSCAN), { kind: 'dscan', count: 3 })
    assert.deepEqual(detect_paste(LOCAL), { kind: 'local', count: 3 })   // names count once
    // One plain line is usually chat, not Local.
    assert.equal(detect_paste('ok thanks'), null)
    assert.equal(detect_paste(''), null)
    assert.equal(detect_paste('https://my.minmatar.org/intel/scans/abc123'), null)
    assert.equal(detect_paste('[Rifter, Tackle]\nDamage Control II\n200mm AutoCannon II'), null)   // a fit from the Fleets window
    assert.equal(detect_paste('[ 2026.10.18 12:00:00 ] Kesra Lund > hi\nJo Smith'), null)
    assert.equal(detect_paste('x'.repeat(200_001)), null)
})

function harness(initial = '') {
    let text = initial
    const copies = []
    let tick = null
    const watch = new ClipboardWatch({
        read: async () => text,
        on_copy: (copied, found) => copies.push([copied, found]),
        timers: { setInterval: fn => { tick = fn; return 1 }, clearInterval: () => { tick = null } },
    })
    return {
        watch, copies,
        copy: next => { text = next },
        tick: () => tick && tick(),
        get running() { return !!tick },
    }
}

test('a new d-scan or Local copy opens; what was on the clipboard before the window came up does not', async () => {
    const h = harness(DSCAN)
    await h.watch.set_active(true)
    await h.tick()
    assert.deepEqual(h.copies, [])
    h.copy(LOCAL)
    await h.tick()
    await h.tick()   // the same copy opens once
    assert.deepEqual(h.copies, [[LOCAL, { kind: 'local', count: 3 }]])
    h.copy('just some text')
    await h.tick()
    h.copy(DSCAN)
    await h.tick()
    assert.deepEqual(h.copies.map(([, found]) => found.kind), ['local', 'dscan'])
})

test('text the window already got by Ctrl+V does not open again', async () => {
    const h = harness()
    await h.watch.set_active(true)
    h.watch.mark_used(DSCAN)
    h.copy(DSCAN)
    await h.tick()
    assert.deepEqual(h.copies, [])
})

test('stopping stops reading, and starting again takes a fresh baseline', async () => {
    const h = harness()
    await h.watch.set_active(true)
    await h.watch.set_active(false)
    assert.equal(h.running, false)
    h.copy(DSCAN)
    await h.watch.set_active(true)
    await h.tick()
    assert.deepEqual(h.copies, [])
})

test('only a hash of the clipboard is kept', async () => {
    const h = harness()
    await h.watch.set_active(true)
    h.copy(LOCAL)
    await h.tick()
    assert.ok(!JSON.stringify(h.watch, (k, v) => (['read', 'on_copy'].includes(k) ? undefined : v)).includes('Kesra'))
})

test('a busy clipboard is skipped, not thrown', async () => {
    const watch = new ClipboardWatch({ read: () => { throw new Error('busy') }, on_copy: () => {}, timers: { setInterval: () => 1, clearInterval: () => {} } })
    await assert.doesNotReject(async () => { await watch.set_active(true); await watch.check() })
    const rejecting = new ClipboardWatch({ read: () => Promise.reject(new Error('busy')), on_copy: () => {}, timers: { setInterval: () => 1, clearInterval: () => {} } })
    await assert.doesNotReject(async () => { await rejecting.set_active(true); await rejecting.check() })
})

test('a copy made while a report is sharing opens once the share is done', async () => {
    let busy = true
    const copies = []
    let text = '', tick = null
    const watch = new ClipboardWatch({
        read: async () => text,
        on_copy: copied => { if (busy) return false; copies.push(copied) },
        timers: { setInterval: fn => { tick = fn; return 1 }, clearInterval: () => { tick = null } },
    })
    await watch.set_active(true)
    text = DSCAN
    await tick()
    assert.equal(copies.length, 0)
    busy = false
    await tick()
    assert.deepEqual(copies, [DSCAN])
    await tick()
    assert.equal(copies.length, 1)
})

// A clipboard whose reads are answered by hand, as Electron's are: later, not at once.
function slow_harness() {
    const answers = []
    const copies = []
    const watch = new ClipboardWatch({
        read: () => new Promise(resolve => answers.push(resolve)),
        on_copy: copied => { copies.push(copied) },
        timers: { setInterval: () => 1, clearInterval: () => {} },
    })
    return { watch, copies, answers }
}

test('a tick while a read is still under way does not start another', async () => {
    const h = slow_harness()
    const started = h.watch.set_active(true)
    await h.watch.check()
    assert.equal(h.answers.length, 1)
    h.answers[0]('')
    await started
    const checked = h.watch.check()
    h.answers[1](DSCAN)
    await checked
    assert.deepEqual(h.copies, [DSCAN])
})

test('a read answered after the window closed opens nothing', async () => {
    const h = slow_harness()
    const started = h.watch.set_active(true)
    h.answers[0]('')
    await started
    const checked = h.watch.check()
    await h.watch.set_active(false)
    h.answers[1](DSCAN)
    await checked
    assert.deepEqual(h.copies, [])
    // Reopened: that same scan is now an old copy, and a slow first read doesn't open it either.
    const again = h.watch.set_active(true)
    h.answers[2](DSCAN)
    await again
    assert.deepEqual(h.copies, [])
})
