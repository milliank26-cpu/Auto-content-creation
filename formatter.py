"""Read-only Dropbox inventory check for SmartNote Document Formatter V1.0."""

import os
import sys
from dropbox import Dropbox
from dropbox.exceptions import ApiError, AuthError, DropboxException

SOURCE_FOLDER = os.getenv("DROPBOX_SOURCE_FOLDER", "/Physics/UNIFIED PHYSICS")


def main() -> int:
    app_key = os.getenv("DROPBOX_APP_KEY")
    app_secret = os.getenv("DROPBOX_APP_SECRET")
    refresh_token = os.getenv("DROPBOX_REFRESH_TOKEN")

    missing = [
        name for name, value in (
            ("DROPBOX_APP_KEY", app_key),
            ("DROPBOX_APP_SECRET", app_secret),
            ("DROPBOX_REFRESH_TOKEN", refresh_token),
        ) if not value
    ]
    if missing:
        print("Missing required environment variables: " + ", ".join(missing))
        return 2

    try:
        dbx = Dropbox(
            oauth2_refresh_token=refresh_token,
            app_key=app_key,
            app_secret=app_secret,
            timeout=30,
        )
        result = dbx.files_list_folder(SOURCE_FOLDER)
        entries = list(result.entries)
        while result.has_more:
            result = dbx.files_list_folder_continue(result.cursor)
            entries.extend(result.entries)

        pdfs = [
            item for item in entries
            if getattr(item, "name", "").lower().endswith(".pdf")
        ]
        pdfs.sort(key=lambda item: item.name.lower())

        total_bytes = sum(getattr(item, "size", 0) or 0 for item in pdfs)
        print(f"Dropbox folder: {SOURCE_FOLDER}")
        print(f"PDF files found: {len(pdfs)}")
        print(f"Total PDF size: {total_bytes:,} bytes")
        print("\nFiles:")
        for item in pdfs:
            print(f"- {item.name} ({getattr(item, 'size', 0):,} bytes)")

        if len(pdfs) != 33:
            print("\nNOTICE: Expected 33 PDFs. Please review the inventory before processing.")
        return 0

    except AuthError:
        print("Dropbox authentication failed. Check the app key, secret, refresh token, and app permissions.")
        return 3
    except ApiError as exc:
        print(f"Dropbox API error: {exc}")
        return 4
    except DropboxException as exc:
        print(f"Dropbox connection error: {exc}")
        return 5
    except Exception as exc:
        print(f"Unexpected error: {type(exc).__name__}: {exc}")
        return 6


if __name__ == "__main__":
    sys.exit(main())
