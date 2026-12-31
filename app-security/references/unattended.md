# The nightly review — what landed today, read by one agent

For the job `security` of `bug-triage`'s one question on automatic jobs. It exists only where the user said yes to it.
Pull requests are read one at a time; this reads the day together, and catches what two of them do only in combination,
or what the quick read passed over.

**Reads and files, nothing else.** Never a push, a fix, a comment on a pull request, the full audit or Strix. Not on GitHub
Actions for a public repository: its log is public. If it starts there, stop and say so.

## Steps

1. `started=$(date +%s)`. Full history, on the latest commit of the integration branch (`develop`, or `main` without
   git-flow). The pinned copy of Cloudflare's skill as in `full-audit.md` §2.
2. `since=$(python3 <skills>/bug-triage/scripts/triage.py unread --repo <owner/name> --job security)`: the last commit a night review finished with, so **the day of a
   night that broke off is read too**. Empty: nothing to read. Then
   `change_review.py start --night --since $since --out <folder outside the repository>`. Exit 10: nothing in it to read. Leave the trace of step 6 all the same, say so and stop.
   Exit 2: it could not start. That is the report, and it is not a pass.
3. One agent reads the packet, as in `change-review.md` step 3. Where no sub-agent can be started, read it yourself, from
   the packet alone. Save the reply, then `finish`. **When it says that files were not read**, do them too with
   `start --files`, up to ten at a time and a new folder each time, the ones that a visitor reaches first. On the first night of
   Mini Shop 75 files had not fitted, and one of the two holes was in those.
4. **Open the code of every finding.** Keep it only if you can name the file, the line, and what a stranger obtains.
5. File each one that stands:

   ```bash
   BUG_TRIAGE_UNATTENDED=1 python3 <skills>/bug-triage/scripts/triage.py file --repo <owner/name> --security --title "…" --body-file <file> --key <key from finish> --from "nightly security review, <commit>"
   ```

   The key is the same every night, so a hole already filed is not filed twice. It is made of the file and the kind of
   defect: when `file` answers with an issue that is already open, **read it**. Before filing, search the open issues for the same
   file and cause: a report written by a person has no such key, and nothing else would notice the double. A different hole in the same file is
   filed again with `-2` after the key. If `file --security` refuses because the private repository is missing, write no
   detail anywhere public: the report says that one finding waits and why.
6. Leave the trace, only if everything was read: without it the next night starts from the same commit.

   ```bash
   python3 <skills>/bug-triage/scripts/triage.py reviewed --repo <owner/name> --commit <last commit read> --commits <how many> --started $started
   ```

   The triage that follows opens its report with it. If the token may not write commit statuses, say so in the report: the next night reads the same again.

## The report

First line: that it was the nightly security review, how many commits it read, how long it took. Then how many findings were
filed, by number, never by title; what was not read; what failed. "Nothing found" is said with the same first line: a
silent night and a night that did not run must not look alike.

Nobody has the chat open at that hour, so the announcement of `change-review.md` comes here. The first conversation of
the next day opens with that line when the review was slow, failed or filed something.
