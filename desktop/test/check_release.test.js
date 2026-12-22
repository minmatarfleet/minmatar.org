const { test } = require('node:test')
const assert = require('node:assert/strict')
const { release_files, missing_files } = require('../scripts/check_release')
const { build } = require('../package.json')

test('a release with every file is complete', () => {
    assert.deepEqual(missing_files('1.2.3', release_files('1.2.3')), [])
})

test('a release split in two is incomplete on both sides', () => {
    assert.deepEqual(missing_files('0.14.0', ['MinmatarFleet-0.14.0-x64.exe.blockmap']), [
        'latest.yml', 'MinmatarFleet-0.14.0-x64.exe', 'MinmatarFleet-0.14.0-portable.exe',
    ])
    assert.deepEqual(missing_files('0.14.0', ['latest.yml', 'MinmatarFleet-0.14.0-x64.exe', 'MinmatarFleet-0.14.0-portable.exe']), [
        'MinmatarFleet-0.14.0-x64.exe.blockmap',
    ])
})

test("another version's files don't count, and neither does an empty release", () => {
    assert.equal(missing_files('0.14.1', release_files('0.14.0')).length, 3)
    assert.equal(missing_files('0.14.1', []).length, 4)
})

test('the names match what electron-builder is told to write', () => {
    const name = (pattern, arch, ext) => pattern.replace('${version}', '1.2.3').replace('${arch}', arch).replace('${ext}', ext)
    assert.ok(release_files('1.2.3').includes(name(build.artifactName || build.win.artifactName, 'x64', 'exe')))
    assert.ok(release_files('1.2.3').includes(name(build.portable.artifactName, 'x64', 'exe')))
})
