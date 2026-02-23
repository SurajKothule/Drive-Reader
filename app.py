import os
import pickle
import json
import io
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

SCOPES = ['https://www.googleapis.com/auth/drive']
TOKEN_FILE = "page_token.json"

# -------------------------
# AUTH
# -------------------------
def authenticate():
    creds = None

    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)

    if not creds:
        flow = InstalledAppFlow.from_client_secrets_file(
            'client_secret.json',
            SCOPES
        )
        creds = flow.run_local_server(port=8000)

        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)

    return creds


# -------------------------
# TOKEN MANAGEMENT
# -------------------------
def get_start_page_token(service):
    response = service.changes().getStartPageToken().execute()
    return response.get("startPageToken")

def load_token():
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, "r") as f:
            return json.load(f).get("page_token")
    return None

def save_token(token):
    with open(TOKEN_FILE, "w") as f:
        json.dump({"page_token": token}, f)


# -------------------------
# DOWNLOAD FILE
# -------------------------
def download_file(service, file_id, file_name):
    # Ensure the "downloads" directory exists
    download_dir = "downloads"
    os.makedirs(download_dir, exist_ok=True)
    
    # Create the full file path inside the downloads directory
    file_path = os.path.join(download_dir, file_name)
    
    request = service.files().get_media(fileId=file_id)
    fh = io.FileIO(file_path, 'wb')
    downloader = MediaIoBaseDownload(fh, request)

    done = False
    while not done:
        status, done = downloader.next_chunk()
        print(f"Downloading {file_name} {int(status.progress() * 100)}%")

    print("Download complete\n")


# -------------------------
# CHECK CHANGES
# -------------------------
def check_changes():
    creds = authenticate()
    service = build('drive', 'v3', credentials=creds)

    page_token = load_token()

    if not page_token:
        page_token = get_start_page_token(service)
        save_token(page_token)
        print("Initial token saved. Run again to detect changes.")
        return

    while page_token:
        response = service.changes().list(
            pageToken=page_token,
            fields="nextPageToken,newStartPageToken,changes(fileId,removed,file(name,mimeType,modifiedTime))"
        ).execute()

        for change in response.get("changes", []):
            if change.get("removed"):
                print("File removed:", change.get("fileId"))
                continue

            file = change.get("file")
            if not file:
                continue

            print("------ FILE UPDATED ------")
            print("Name:", file.get("name"))
            print("ID:", change.get("fileId"))
            print("Modified:", file.get("modifiedTime"))
            print("--------------------------")

            download_file(service, change.get("fileId"), file.get("name"))

        if "newStartPageToken" in response:
            save_token(response["newStartPageToken"])

        page_token = response.get("nextPageToken")


if __name__ == "__main__":
    check_changes()