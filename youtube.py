"""Upload a video to your YouTube channel. Runs on your PC, not in Docker: the first time, it opens your browser.

Needs .env.youtube.json, the "Desktop app" OAuth client file from https://console.cloud.google.com/apis/credentials.
"""
import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).parent
CLIENT, TOKEN = HERE / ".env.youtube.json", HERE / ".env.youtube.token.json"  # .gitignore covers .env.*
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
API_URL = "https://www.googleapis.com/youtube/v3"
SCOPE = "https://www.googleapis.com/auth/youtube"  # manages the whole channel: playlists need more than uploading
SIGN_IN_TIME = 300  # seconds


def upload(video: Path, title: str, description: str, privacy: str, playlist: str) -> str:
    """Returns the address of the uploaded video. An empty playlist name means none."""
    token = _access_token()
    details = {
        "snippet": {"title": title, "description": description, "categoryId": "20"},  # Gaming
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    data = video.read_bytes()
    session = _request(
        f"{UPLOAD_URL}?uploadType=resumable&part=snippet,status",
        json.dumps(details).encode(),
        {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": "video/mp4",
            "X-Upload-Content-Length": str(len(data)),
        },
    )
    # Not retried: a second try after a lost answer could post the video twice
    with _request(session.headers["Location"], data, {"Content-Type": "video/mp4"}, "PUT") as response:
        answer = json.load(response)
    actual = answer.get("status", {}).get("privacyStatus", privacy)
    if actual != privacy:
        print(f"YouTube made the video {actual} instead of {privacy}")
    if playlist:
        # The video is online by now, so a problem here must not look like a failed upload
        try:
            _add_to_playlist(token, answer["id"], playlist)
        except (GoogleError, OSError) as error:
            print(f"The video is uploaded, but not in the playlist {playlist}. {error}")
    return f"https://youtu.be/{answer['id']}"


def _add_to_playlist(token: str, video_id: str, name: str):
    playlist_id, page = None, ""
    while playlist_id is None and page is not None:
        found = _api(token, f"playlists?part=snippet&mine=true&maxResults=50&pageToken={page}")
        playlist_id = next((p["id"] for p in found["items"] if p["snippet"]["title"] == name), None)
        page = found.get("nextPageToken")
    if playlist_id is None:
        # Unlisted, because a public playlist would show its unlisted videos to everyone
        details = {"snippet": {"title": name}, "status": {"privacyStatus": "unlisted"}}
        playlist_id = _api(token, "playlists?part=snippet,status", details)["id"]
    item = {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}
    _api(token, "playlistItems?part=snippet", {"snippet": item})
    print(f"Playlist {name}: https://www.youtube.com/playlist?list={playlist_id}")


def _api(token: str, path: str, body: dict | None = None) -> dict:
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}
    data = json.dumps(body).encode() if body else None
    with _request(f"{API_URL}/{path}", data, headers, "POST" if body else "GET") as response:
        return json.load(response)


def _access_token() -> str:
    if not CLIENT.exists():
        raise SystemExit(f"Missing {CLIENT.name}: download the OAuth client file from Google and save it there.")
    client = json.loads(CLIENT.read_text()).get("installed")
    if not client:
        raise SystemExit(f'{CLIENT.name} is not for a "Desktop app". Create a client of that type.')
    keys = {"client_id": client["client_id"], "client_secret": client["client_secret"]}
    if TOKEN.exists():
        refresh = json.loads(TOKEN.read_text())["refresh_token"]
        try:
            return _token({**keys, "grant_type": "refresh_token", "refresh_token": refresh})["access_token"]
        except GoogleError as error:
            if "invalid_grant" not in str(error):
                raise
            print("Your YouTube sign-in has expired.")
    answer = _sign_in(keys)
    TOKEN.write_text(json.dumps({"refresh_token": answer["refresh_token"]}))
    return answer["access_token"]


def _sign_in(keys: dict) -> dict:
    """Ask for permission in the browser. Google sends the answer to a tiny web server on this PC."""
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    answer = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            ours = secrets.compare_digest(query.get("state", ""), state)
            if ours:
                answer.update(query)
            self.send_response(200 if ours else 404)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            if ours:
                self.wfile.write(b"Done. You can close this tab and go back to the terminal.")

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        redirect = f"http://127.0.0.1:{server.server_port}"
        query = {
            "client_id": keys["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
            "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
            "access_type": "offline", "prompt": "consent",
        }
        address = f"{AUTH_URL}?{urllib.parse.urlencode(query)}"
        print(f"Approve the upload in your browser. If it did not open, go to:\n{address}", flush=True)
        webbrowser.open(address)
        server.timeout, end = 1, time.time() + SIGN_IN_TIME
        while not answer and time.time() < end:
            server.handle_request()
    if "code" not in answer:
        raise SystemExit(f"No permission from YouTube: {answer.get('error', 'no answer in time')}")
    return _token(
        {**keys, "grant_type": "authorization_code", "code": answer["code"], "redirect_uri": redirect}
        | {"code_verifier": verifier}
    )


class GoogleError(Exception):
    pass


def _token(fields: dict) -> dict:
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    with _request(TOKEN_URL, urllib.parse.urlencode(fields).encode(), headers) as response:
        return json.load(response)


def _request(url: str, data: bytes | None, headers: dict, method: str = "POST"):
    try:
        return urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method), timeout=300)
    except urllib.error.HTTPError as error:
        raise GoogleError(f"Google answered {error.code}: {error.read().decode(errors='replace')}") from None
