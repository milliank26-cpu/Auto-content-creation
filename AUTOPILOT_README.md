# SmartNote Scenario Autopilot — Build 01

Python is the automation controller; Gemini performs refinement; Dropbox stores source and output; SQLite records durable progress.

## GitHub Actions secrets
- DROPBOX_APP_KEY
- DROPBOX_APP_SECRET
- DROPBOX_REFRESH_TOKEN
- GEMINI_API_KEY

## Dropbox folders
Upload `.docx` or `.txt` source files to `/SmartNote/Scenario Sources`.
New refined files and QA JSON records go to `/SmartNote/Scenario Refined`.
Original files are never overwritten or deleted.

## Run
Commit this package to the repository's main branch, add the four secrets, then run
Actions → SmartNote Scenario Autopilot. Each run processes up to 40 documents and
launches another run while work remains. The scheduled run catches unfinished work.

Build 01 pilot limitation: one scenario per DOCX/TXT file. Documents containing
multiple scenarios are not automatically split; they need a later boundary-aware
intake stage. Unknown generator type is flagged for review, never guessed.

Gemini quota and API availability determine throughput. No billing, paid fallback,
or model switch is enabled automatically. Machine QA does not replace human
proofreading of accepted scenarios.
