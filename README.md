# SmartNote Document Formatter V1.0

This is the starter foundation for the Smart Note Physics PDF formatter.

## What this first version does
- Connects to Dropbox using an API refresh token.
- Reads the `/Physics/UNIFIED PHYSICS` folder.
- Lists the PDF files and reports their count and total size.
- Does not edit, move, delete, or overwrite any Dropbox files.

**This is an inventory/access test, not yet the PDF formatter.** PDF extraction, reconstruction, formatting, quality checks, checkpoints, output uploads, and daily reports will be added after the connection test is verified.

## Dropbox setup
Create a Dropbox app in the Dropbox developer console:
- Choose **Full Dropbox** access because the source folder is under `/Physics`.
- Grant the minimum scope needed for this first read-only test: `files.metadata.read`.
- Generate an OAuth refresh token for the app.

Never put the app secret or refresh token in this repository.

## GitHub Actions secrets
In the GitHub repository, open Settings → Secrets and variables → Actions and add:
- `DROPBOX_APP_KEY`
- `DROPBOX_APP_SECRET`
- `DROPBOX_REFRESH_TOKEN`

The workflow runs every 30 minutes and can also be started manually. GitHub's scheduled runs are not guaranteed to start at an exact minute and are subject to GitHub Actions usage limits.

## Local run
Use Python 3.11 or newer:

```bash
python -m pip install -r requirements.txt
export DROPBOX_APP_KEY="your-app-key"
export DROPBOX_APP_SECRET="your-app-secret"
export DROPBOX_REFRESH_TOKEN="your-refresh-token"
python formatter.py
```

## Safety
- The inventory script is read-only.
- Original PDFs are not modified.
- No paid fallback or automatic upgrade is configured.
- Never commit credentials or token files.
- Later processing must use checkpoints and stop safely on authentication, quota, or uncertain document-reconstruction errors.

## Planned development
1. Verify Dropbox access and inventory the 33 source PDFs.
2. Inspect Topic 1 and test PDF extraction/reconstruction.
3. Produce one pilot formatted document in a separate output folder.
4. Compare source and output, including equations, symbols, diagrams, numbering, and all scenario content.
5. Add checkpointed batch processing and output uploads.
6. Add quality reporting and the requested daily report after a delivery channel is configured.
