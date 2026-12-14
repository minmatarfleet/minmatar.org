Overview
========
Eve combat log analyzer framework, for extracting useful information from the combat logs automatically recorded by the Eve Online client.

Usage
=====
In the Eve client, select `Utilities` on the NeoCom, then `Logs and Messages`. Use the "more" menu (three vertical dots) in the top right and "Copy Log to Clipboard".

Paste from the clipboard into the request body for the `/api/combatlog/` endpoint.

Alternatively, select an existing file from `$HOME\Documents\EVE\logs\Gamelogs`.

Uploads and limits
==================
`POST /api/combatlog` takes the log as `text/plain`, `application/gzip` or `application/zip` (the first file in the archive, stored or deflated). `upload.py` reads it.

* A log may be up to 8 MB and 100,000 lines (`MAX_LOG_BYTES`, `MAX_LOG_LINES`). The limits apply to the log itself: a compressed upload is inflated no further than the size limit.
* Django refuses a request body over 2.5 MB before this code runs (`DATA_UPLOAD_MAX_MEMORY_SIZE`, not changed here). So a plain text log is limited to 2.5 MB, and the 8 MB is what a gzip or zip upload may inflate to. The website sends gzip.
* A gzip upload may be up to 100 members joined (`MAX_GZIP_MEMBERS`); the website sends one.
* An upload over a limit, or one that can't be read (not gzip or zip, cut short, damaged, encrypted, not UTF-8), gets a 400 whose `detail` says why. Nothing is stored.
* A combat line whose amount is not a whole number is left out of the analysis.

TO-DO
=====
* Capture character name from "Listener:" line
* Filter events by time range
* Capture system name changes and add to events
* Store high level stats (eg total damage) in database
* Capture max DPS dealt and received (10s period)
* Query by fleet ID, restricted to fleet commander
* Query by doctrine ID, restricted to Doctrines team

Done
----
* Initial API implementation
* Initial Frontend implementation
* Save to database if linked to doctrine or fleet
* API to retrieve saved combat log
* Combat log query API
