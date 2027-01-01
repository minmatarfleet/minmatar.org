# Security

## Reporting a vulnerability

Please report security problems privately. This repository is public, so don't put them in an issue, a pull request or a
Discord channel until they are fixed.

Use GitHub's private form: [Report a vulnerability](https://github.com/minmatarfleet/minmatar.org/security/advisories/new).
If you can't use it, send a tech lead a direct message on the alliance Discord.

Say which page or endpoint is affected, how to reproduce the problem, and what someone could do with it. Test only with
your own account, and don't read or change other pilots' data.

If you would like credit, tell us the name and link to use. We add it below once the fix is live.

## Acknowledgements

Thank you to the people who found security problems and reported them privately:

| Reporter | Reported | Finding | Fix |
| --- | --- | --- | --- |
| sav ([@savannalovesyou](https://github.com/savannalovesyou)) | December 14, 2026 | Reflected cross-site scripting (XSS) on the account page of my.minmatar.org | [#3558](https://github.com/minmatarfleet/minmatar.org/pull/3558), live the same day |
| sav ([@savannalovesyou](https://github.com/savannalovesyou)) | December 30, 2026 | [Cross-site scripting (XSS) through the /rust component library](https://github.com/minmatarfleet/minmatar.org/security/advisories/GHSA-w625-rpvv-q9mf) | [#4161](https://github.com/minmatarfleet/minmatar.org/pull/4161), live the same day |
