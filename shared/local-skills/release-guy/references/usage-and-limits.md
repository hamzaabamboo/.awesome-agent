# Usage, limits and traffic

Read this when a service runs on a metered or free plan, or when a bill, a quota warning or a traffic spike appears.

## Freeze the limits

One row per metered resource on the release path: outgoing transfer, database size, function runs and runtime, CI minutes, stored CI artifacts, deploys. For each: included amount, used this cycle, reset date, what happens at the limit, and whether the limit belongs to the project or the whole account. Read them from the provider, not from memory.

Project the use to the end of the cycle twice, at the average rate and at the current rate, and state what is left per hour. A service passes only when both stay under the limit, or the owner has accepted the overrun.

## Find the spender

1. **Save the logs first.** Free plans keep request logs for a day, some for an hour. Store counts per hour, path, status and user agent before anything else.
2. **Name the project from its own counters.** A usage chart often adds up every project of the account.
3. **Explain the number.** Calls × bytes per answer must come close to the chart. Take calls and rows from the database's statement statistics and measure one real answer. A gap means another source is still missing.
4. **Tell people from machines.** An even rate through the night is a machine. Look for the user agent at the outermost layer (CDN or host): the database only sees the site's own server.
5. **Subtract your own checks.** Give release checks a recognisable user agent and note their time.
6. **Check whether it still runs.** Two readings of the same counter, some minutes apart.

## Usual causes

| Cause | How to see it | Fix |
| --- | --- | --- |
| Whole dataset fetched for every page | Many calls, one large answer, same size each time | Keep a copy, ask only for a checksum or version, fetch the full answer when it changed |
| Every new server instance starts empty | Full reads follow instance starts, not data changes | Start from the copy in the page cache and confirm its checksum |
| Crawl trap | Distinct internal links (path and query) in the built pages far exceed the real pages | See below |
| Direct database access replaced an HTTP API | The old bar in the chart falls while another category grows; bytes per answer rise | Database drivers send results uncompressed; add up every transfer category before calling it fixed |
| Client loops | Fixed intervals per open tab, sync on every login event, retries without backoff | Interval, single flight, backoff |
| CI builds too much | Minutes per job and branch; the same commit built twice | Heavy artifacts only on the release branch and by hand; push a commit to one branch |

Query the cheap check and the full read as two separate statements. Each then has its own counter, and the fix can be proven later.

### Crawl trap

Links that carry the visitor's origin or filters on to the next page give one page thousands of addresses, and a cache keyed by address treats each as new. Fix in this order:

1. Stop producing those links. Follow every link type both ways, because the second hop multiplies the first.
2. Let the server treat all addresses of one page as that page.
3. Cover them in `robots.txt`, detail pages included (`/items/*?`, not only `/items?`). Keep content that is addressed by a parameter open, and keep link-preview crawlers allowed.

`robots.txt` works within about a day and only for crawlers that obey it, so it never stands alone.

## Prove it

- Take a counter reading before the release, then several over at least 15 minutes after it. Report the reads that filled the empty cache apart from the rest.
- Say which part is proven (a counter that stands still) and which is an estimate. The provider's own chart of the next full day closes the check.
- Transfer already used stays used until the cycle resets.

## While a limit is close

Run every check on the computer first, collect changes into one release, push once to one branch, and start no re-runs. Know what `[skip ci]` does before using it: on the newest pushed commit it suppresses the whole run, so code pushed along with it is not deployed.
