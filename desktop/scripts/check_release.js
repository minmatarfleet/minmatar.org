// Checks a release has every file the updater and the download page need. Used by .github/workflows/desktop.yml.
//
//   node scripts/check_release.js <asset names...>
//
// electron-builder uploads several files at once. When no release exists yet, two of them can each create one, and
// the files end up split between two releases with the same tag (v0.14.0): the workflow creates the draft itself, and
// publishes it only once this passes.

const release_files = version => [
    'latest.yml',
    `MinmatarFleet-${version}-x64.exe`,
    `MinmatarFleet-${version}-x64.exe.blockmap`,
    `MinmatarFleet-${version}-portable.exe`,
]

const missing_files = (version, names) => release_files(version).filter(name => !names.includes(name))

if (require.main === module) {
    const { version } = require('../package.json')
    const missing = missing_files(version, process.argv.slice(2))
    if (missing.length) {
        console.log(`::error::v${version} is missing ${missing.join(', ')}; it stays a draft. Run the workflow again.`)
        process.exit(1)
    }
    console.log(`v${version} has every file.`)
}

module.exports = { release_files, missing_files }
