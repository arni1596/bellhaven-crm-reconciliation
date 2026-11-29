# Video check

File: `demo/bellhaven-review.mp4`

Duration: 59.1 seconds. 1440×900. H.264. No audio track. The labels on screen are the captions. It plays.

This is not footage of the original approvals. Those clicks were not recorded. The first 46 seconds use a copy of the decision database in fixture mode. Approve cannot reach the CRM. The last 13 seconds are a page built from a separate read-only account download taken while the video was recorded. The real ledger was not changed. It still has 25 applied, 1 rejected, 1 pending, and 2 superseded. The copy shows 30 stored rows because one local demo row was added for the button.

| Time | What is on screen | Requirement | Status |
|---|---|---|---|
| 0:00–0:09 | Banner: database copy, fixture mode, Approve cannot reach the CRM. Pending list shows Kettering and a row named LOCAL DEMO COPY. | The recording is labeled as not a new live write. | Shown |
| 0:09–0:15 | Grove City name before and after. Last outcome: wrote true, verified true, account `001TZCSTBZFM6K5BGN`. | Approved name correction and its stored read-back. | Shown. This is the stored result, not a new PATCH. |
| 0:15–0:22 | Status rejected. Ashtabula website street 3156 W Prospect Rd. CRM billing street PO Box 517. | Rejection, and why the billing address stayed. | Shown |
| 0:22–0:28 | Marietta under Cedar Trail, revenue 51,250, AR 3,800. The change table keeps the parent and points `chow_current_account` at `001F49761B31896CE5`. | Why CHOW preserves the billed account. | Shown |
| 0:28–0:34 | Kettering pending. Three accounts at 3313 Wilmington Pike. No survivor selected. | Ambiguity left unresolved. | Shown |
| 0:34–0:38 | LOCAL DEMO COPY. Approve with the box unchecked: “Nothing was sent.” | The confirmation gate. | Shown on the copy only |
| 0:38–0:42 | Box checked, Approve again: “Approve did not run.” The variable name `CLIPBOARD_CRM_TOKEN` is on screen. No token value. | A confirmed click still does not write from this recording. | Shown |
| 0:42–0:46 | Reject on that same demo row: “Rejected. This item will not come back unless the evidence changes.” | The Reject button. | Shown on the copy only. Ashtabula’s real rejection is the earlier screen. |
| 0:46–0:59 | “What the CRM says now.” 127 accounts. Grove City has the corrected name. Ashtabula is still PO Box 517. Marietta’s billed account still has 51,250 and 3,800 and the successor id. The successor is under Bellhaven and is not a duplicate. | An approved change reflected by a later read, without another write. | Shown |

No credential value is visible. The CRM column inside a proposal is the evidence saved with that proposal. The Grove City demo row still shows the old name in that column because it was copied from the original proposal. The corrected name is the last screen.
