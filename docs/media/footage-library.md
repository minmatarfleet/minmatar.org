# Footage library

The alliance's original recordings, kept for good so that shorts and videos can be cut from them later. Publishing's
bucket ([README.md](README.md)) deletes a file once its post is out; nothing here deletes one.

Superusers use it through the Minmatar Fleet connector (the pilot MCP, [agent-media-access.md](../auth/agent-media-access.md)). There is no web
page yet.

## Storing recordings

Ask Claude, on the computer that has the files, to store a folder in the footage library. It:

1. downloads `scripts/footage_upload.py` (Python 3.8 or later, nothing else to install) and runs
   `python footage_upload.py FOLDER --list`, which prints the MP4, MOV and MKV files;
2. gives that list to `start_footage_upload`, which answers an **upload code**;
3. runs `python footage_upload.py FOLDER` with the code in `FOOTAGE_UPLOAD_CODE`.

The files go straight from the computer to storage in parts of 100 MB, three at a time. They don't pass through the site or
through Claude, and the computer holds no storage key. A part that makes no progress for 2 minutes is sent again. After a stop, run the script again: it sends only the missing
parts. Storage drops an unfinished file 7 days after it began, and that file then starts over. Files are up to 200 GB each and 200 a call.

**Keep the originals until the script says every file of the upload is stored**, and lists no other videos. It names the videos in
the folder that the code didn't cover (more than 200, added later, a type we don't keep, or without an extension). It compares the checksum of every part
with the file on the computer, and the site refuses to join a file with a part that differs. It never changes, moves or
deletes a file.

## Finding and using them

`find_footage` searches names, people, systems, descriptions and tags. With a `footage_id` it also gives a 6-hour link to the
file; ffmpeg can cut from the link without downloading the whole file. `describe_footage` sets who recorded it (the
maker is credited on screen), the system, the date, what happens, whether the game's interface shows, and tags.
`needs_details` marks the recordings without a maker or a description.

## How it works

- `backend/publishing/footage.py`, and a `Footage` row per file. The storage class adds uploads in parts to publishing's
  `B2Storage`, on a bucket of its own.
- **Upload code:** a signed name of the batch, for a week. It opens only that batch's files at
  `/api/publishing/footage/upload`, and works only while the sign-in or key that asked for it does, and while the **Agent
  media settings** switches are on. Each call checks that again. A link already given lasts an hour.
- **The same file again** (name and size, by the same person) is the same row: it resumes, or is already stored. Before
  the script says "already stored", the site checks that storage still has the file, and the script compares its first,
  middle and last parts, so a different recording with the same name and size isn't skipped.
- **Lost answers:** when storage has the whole file but the site never heard so, the next call finds it and settles it.

## Setting it up

1. Make a private bucket, separate from publishing's, and a key limited to it.
2. Give the bucket one lifecycle rule: cancel unfinished large files after 7 days. It must **not** hide or delete
   finished files.
3. Set `FOOTAGE_B2_KEY_ID`, `FOOTAGE_B2_APPLICATION_KEY` and `FOOTAGE_B2_BUCKET`. `FOOTAGE_B2_ENDPOINT` and
   `FOOTAGE_B2_REGION` are publishing's unless set.
4. Check the storage account's daily caps: reaching one stops uploads, and the backups share the account.

To delete a recording, a person deletes the file in the storage console. Its row stays; uploading
the recording again fills it.
