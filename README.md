# SmartNote Formatter V1.1 — Topic 1 Download Pilot

This pilot downloads the original Topic 1 PDF from `/Physics/UNIFIED PHYSICS` in Dropbox and uploads it as a GitHub Actions artifact named `topic1-source-pdf`.

It does not edit, rename, move, delete, or upload anything to Dropbox. The downloaded file exists only in the GitHub Actions runner and artifact for seven days.

## Run
1. Open the repository on GitHub.
2. Select Actions.
3. Select `SmartNote Topic 1 Download Pilot`.
4. Select `Run workflow`.
5. Wait for the run to complete successfully.
6. Download the `topic1-source-pdf` artifact from the run summary.

Required repository Actions secrets: `DROPBOX_APP_KEY`, `DROPBOX_APP_SECRET`, and `DROPBOX_REFRESH_TOKEN`.
