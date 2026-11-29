# Requirement check

Verified on 29 Nov 2026 from the website, a read-only account download, the local ledger, and `pytest`. No CRM write was sent for this check.

| Requirement | Where | Evidence | Gap | Needed before submission |
|---|---|---|---|---|
| Website extraction | `bellhaven/scrape.py` | Read-only scrape returned 35 facilities, including Findlay from the homepage. | None for the count. | No |
| CRM match and reconciliation | `bellhaven/match.py`, `bellhaven/proposals.py` | 29 stored proposals. Address key is street, city, and state. | Kettering has no survivor. | No. Leaving it open is the decision. |
| Missing facilities | Create proposals | Four applied creates. Account count 121 to 127 includes those four plus two CHOW successors. | None found on the re-read. | No |
| Outdated facility fields | Field-correction proposals | Eight applied field corrections. Grove City’s later read shows the corrected name. | Phone and administrator are shown, not patched. | No |
| Parent correction | `ownership` path in `proposals.py` | Lima, Findlay, and Zanesville were re-parented because one balance was zero. | Other non-Bellhaven accounts still have blank parents. They were not in this batch. | No |
| Duplicates | `choose_survivor`, duplicate proposals | Five applied inactivations. SQL labels them `recorded_duplicate`, not CHOW. | Kettering is not in that five. | No |
| CHOW history | `bellhaven/apply.py` | Marietta `001A34WFSUYHCRBLFT` still has revenue 51,250, AR 3,800, Cedar Trail, and successor `001F49761B31896CE5`. Tiffin matches the same pattern at 84,000 and 12,400. | The proof uses the local pre-change file. Without it, SQL says NOT VERIFIED. | No |
| Human approval | `bellhaven/app.py` | Applied rows exist only after the confirmed batch. The app requires the confirmation box before a live write. | The original clicks were not filmed. | The video covers the gate on a labeled copy. |
| Rejection | `mark_rejected` | Ashtabula is rejected. A later read still shows PO Box 517. | None. | No |
| Approved CRM changes | `bellhaven/apply.py` | 25 applied. Each result in the ledger was verified by GET at the time. A later download still has 127 accounts and the Grove City, Ashtabula, and Marietta facts above. | I did not re-open all 25 accounts field by field in this pass. | No. The ledger plus the targeted re-read is the evidence. |
| Scheduled repeat run | `schedule/daily.cron` | The command is `python -m bellhaven pipeline`, which only reads. | The path in the file is a placeholder until it is installed on a machine. It has not been observed firing on a scheduler. | No, if the reviewer can see the command. Say it is not installed on a server. |
| Idempotency and saved decisions | `bellhaven/store.py`, `INCIDENT.md` | Rejected and applied rows stay put. The two bad CHOW-successor duplicate proposals are superseded and were not sent. Tests cover that rerun. | A lost POST is recovered by search, not by an API idempotency key. The API does not offer one. | No |
| Errors | `apply.py` stale check and read-back | Tests cover a failed create, a partial CHOW, and a refused self-duplicate. | I have not forced a live API failure since the batch. | No |
| Local app | `bellhaven/app.py` | Opens the stored queue. Fixture mode cannot write. | Needs a token to refresh the live queue. | No |
| Public source repository | https://github.com/arni1596/bellhaven-crm-reconciliation | Public and pushed from this project. `.env`, `data/*.db`, `data/*.json`, and `data/*.sqlite` are ignored. Tracked files have no token. | None for the repository itself. | No |
| Short demonstration | `demo/bellhaven-review.mp4`, `VIDEO_QA.md` | The file is 59 seconds. It plays. It separates stored decisions, a labeled local button demo, and a later read-only download. | No voiceover. It is not footage of the original approval clicks. | No, if `VIDEO_QA.md` is included. |
| Time spent | `WRITEUP.md` | Approximately 3.6 hours of focused work, excluding unattended AI processing time. | None. This is the number supplied for the submission. | No |
| Approach and AI use | `WRITEUP.md` | States what was generated and what was checked against the live reads and tests. | None. | No |
| Next steps | `WRITEUP.md` | Ranked by the operational risk, not by new tools. | None. | No |
| Walkthrough readiness | `INTERVIEW.md` | Uses the real functions, the three decisions, the SQL, and three small edits. | Prior-job stories are placeholders until a resume is in the workspace. | Your own examples, if you want to use a prior job. |
