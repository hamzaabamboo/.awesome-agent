# Moving, restoring and deleting production data

Read this when a release changes the database, file storage or login provider, restores a backup, or removes an old copy.

## Rehearse

Run the move with a copy of the real data, through the real deploy script, on the same database and storage versions as production, with the memory the host really has free. Rehearse the failures too: missing setting, wrong key, storage down, database restart, deploy killed halfway.

## Switch

1. Check the new database and storage with the production settings while the old server still runs. Stop here on any failure.
2. Copy files while the old server runs. Then stop writes and load the rows in one transaction.
3. Compare at the destination: every table row by row, every file by hash after downloading it back. An upload that reports success, or a matching size, proves nothing.
4. Write a receipt with a fingerprint of the source. A repeated run continues when source and destination match the receipt, and refuses when the source changed or the settings point to another or an empty database.
5. Until the new server is healthy, any exit starts the old one again. Measure the downtime with an outside probe.
6. Take a backup right before and right after, and compare them table by table.

Clients that sync need to notice that they talk to another database. Give it a new identity after a restore, or devices silently miss changes. A database outage answers 5xx, because clients treat 401 as a lost login.

Database copies usually leave out files. A backup counts only after a restore into an empty database and bucket has worked.

## Break it before users do

Run the release image in a container limited to the host's free memory and check, in several rounds, because such faults show up in some runs only:

- many photos and several large files at the same time,
- storage cut in the middle of a transfer,
- database connections closed during writes.

Pass means: no restart, no damaged file served, every confirmed write stored, and **the next write after the fault succeeds**. A pool can keep a broken connection whose lock blocks all later writes while the health check stays green.

Check the hash after every transfer. Client libraries can report a cut-off file as complete, and a download written over a longer existing file can leave the old bytes at the end. Use a new file name each time.

## Delete the old copy

Do it last, as its own step, when all of these hold on the same day:

- The owner approved this deletion, with the paths and what is lost as a way back.
- Every old row and file is present in the new store, shown by a fresh comparison and the receipt.
- A backup on another machine holds the old copy, verified by hash.
- No process or container uses the paths.

Look for what a count hides: a write-ahead log next to a database file holds its newest rows, and media folders can hold keys. Identify every file without a record before deleting.

Keep the comparison code until the copy is gone; the last check needs it. An agent on another computer cannot see the approval and is right to refuse. Let the owner write in its thread, or make the deletion a reviewed one-time step of the next deploy, after the health check, and remove the step in the next commit.
