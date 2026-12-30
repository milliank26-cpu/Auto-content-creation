"""Download one original SmartNote Physics PDF from Dropbox; never edits or uploads it."""
import os, re, sys
from pathlib import Path
from dropbox import Dropbox
from dropbox.exceptions import AuthError, ApiError, DropboxException

SOURCE_FOLDER = os.getenv("DROPBOX_SOURCE_FOLDER", "/Physics/UNIFIED PHYSICS")
TOPIC_NUMBER = int(os.getenv("TOPIC_NUMBER", "1"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "downloaded"))

def main():
    app_key = os.getenv("DROPBOX_APP_KEY")
    app_secret = os.getenv("DROPBOX_APP_SECRET")
    refresh_token = os.getenv("DROPBOX_REFRESH_TOKEN")
    if not all((app_key, app_secret, refresh_token)):
        print("ERROR: Dropbox GitHub secrets are missing.")
        return 2
    if not 1 <= TOPIC_NUMBER <= 33:
        print("ERROR: Topic number must be between 1 and 33.")
        return 2
    try:
        dbx = Dropbox(oauth2_refresh_token=refresh_token, app_key=app_key, app_secret=app_secret, timeout=60)
        result = dbx.files_list_folder(SOURCE_FOLDER)
        entries = list(result.entries)
        while result.has_more:
            result = dbx.files_list_folder_continue(result.cursor)
            entries.extend(result.entries)
        prefix = f"{TOPIC_NUMBER:02d} -"
        matches = [e for e in entries if getattr(e, "name", "").lower().endswith(".pdf") and e.name.startswith(prefix)]
        if len(matches) != 1:
            print(f"ERROR: Expected exactly one PDF beginning '{prefix}', found {len(matches)}.")
            for e in matches: print(e.name)
            return 3
        item = matches[0]
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        target = OUTPUT_DIR / item.name
        metadata, response = dbx.files_download(item.path_lower)
        with target.open("wb") as f:
            f.write(response.content)
        print(f"Downloaded original: {item.name}")
        print(f"Dropbox size: {item.size:,} bytes; downloaded size: {target.stat().st_size:,} bytes")
        if target.stat().st_size != item.size:
            target.unlink(missing_ok=True)
            print("ERROR: Download size mismatch; incomplete file removed from runner.")
            return 4
        print("The Dropbox original was not changed.")
        return 0
    except AuthError:
        print("ERROR: Dropbox authentication failed. Check the saved GitHub secrets and app permissions.")
        return 5
    except ApiError as exc:
        print(f"ERROR: Dropbox API error: {exc}")
        return 6
    except DropboxException as exc:
        print(f"ERROR: Dropbox connection error: {exc}")
        return 7
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}")
        return 8

if __name__ == "__main__":
    sys.exit(main())
