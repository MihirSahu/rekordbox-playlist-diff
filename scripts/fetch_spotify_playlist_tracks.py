#!/usr/bin/env python3
"""Fetch clean track names from a Spotify playlist."""

from __future__ import annotations

import argparse
import base64
import secrets
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any


DEFAULT_OUTPUT_DIR = Path("output")
DEFAULT_TOKEN_CACHE = Path(".spotify_token.json")
DEFAULT_REDIRECT_URI = "http://127.0.0.1:8888/callback"
SPOTIFY_AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_PLAYLIST_URL = "https://api.spotify.com/v1/playlists/{playlist_id}/items"
USER_AUTH_SCOPE = "playlist-read-private"


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.strip().split())


def display_name(artist: str, title: str) -> str:
    if artist and title:
        return f"{artist} - {title}"
    return title or artist


def normalize_display_name(value: str) -> str:
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", ascii_value.lower())).strip()


def load_dotenv(path: Path = Path(".env")) -> None:
    if not path.exists():
        return

    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue

        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def is_token_expired(token_data: dict[str, Any]) -> bool:
    return time.time() >= float(token_data.get("expires_at", 0)) - 60


def read_token_cache(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_token_cache(path: Path, token_data: dict[str, Any]) -> None:
    path.write_text(json.dumps(token_data, indent=2) + "\n", encoding="utf-8")


def with_expiry(token_data: dict[str, Any]) -> dict[str, Any]:
    expires_in = int(token_data.get("expires_in", 3600))
    return {**token_data, "expires_at": time.time() + expires_in}


def playlist_id_from_input(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("playlist URL or ID is required")

    if "open.spotify.com" in value:
        parsed = urllib.parse.urlparse(value)
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2 and parts[0] == "playlist":
            return parts[1]

    if value.startswith("spotify:playlist:"):
        return value.rsplit(":", 1)[-1]

    return value


def spotify_request(url: str, *, data: bytes | None = None, headers: dict[str, str] | None = None) -> dict[str, Any]:
    request = urllib.request.Request(url, data=data, headers=headers or {})
    if data is not None:
        request.method = "POST"

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Spotify API request failed ({error.code}): {body}") from error


def token_request(client_id: str, client_secret: str, payload: dict[str, str]) -> dict[str, Any]:
    credentials = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    return spotify_request(
        SPOTIFY_TOKEN_URL,
        data=urllib.parse.urlencode(payload).encode("ascii"),
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )


def get_client_credentials_token(client_id: str, client_secret: str) -> str:
    data = token_request(client_id, client_secret, {"grant_type": "client_credentials"})
    return data["access_token"]


def refresh_user_token(client_id: str, client_secret: str, refresh_token: str) -> dict[str, Any]:
    data = token_request(
        client_id,
        client_secret,
        {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
    )
    if "refresh_token" not in data:
        data["refresh_token"] = refresh_token
    return with_expiry(data)


class CallbackHandler(BaseHTTPRequestHandler):
    server: "CallbackServer"

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        self.server.auth_code = query.get("code", [""])[0]
        self.server.auth_state = query.get("state", [""])[0]
        self.server.auth_error = query.get("error", [""])[0]

        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        if self.server.auth_error:
            self.wfile.write(f"Spotify authorization failed: {self.server.auth_error}\n".encode("utf-8"))
        else:
            self.wfile.write(b"Spotify authorization complete. You can close this browser tab.\n")

        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def log_message(self, format: str, *args: Any) -> None:
        return


class CallbackServer(HTTPServer):
    auth_code = ""
    auth_state = ""
    auth_error = ""


def receive_authorization_code(redirect_uri: str, expected_state: str) -> str:
    parsed = urllib.parse.urlparse(redirect_uri)
    if parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise RuntimeError("SPOTIFY_REDIRECT_URI must use localhost or 127.0.0.1 for the built-in callback server.")

    server = CallbackServer((parsed.hostname or "127.0.0.1", parsed.port or 80), CallbackHandler)
    print(f"Waiting for Spotify callback on {redirect_uri}")
    server.serve_forever()
    server.server_close()

    if server.auth_error:
        raise RuntimeError(f"Spotify authorization failed: {server.auth_error}")
    if not server.auth_code:
        raise RuntimeError("Spotify authorization did not return an authorization code.")
    if server.auth_state != expected_state:
        raise RuntimeError("Spotify authorization state mismatch.")
    return server.auth_code


def authorize_user(client_id: str, client_secret: str, redirect_uri: str) -> dict[str, Any]:
    state = secrets.token_urlsafe(24)
    params = {
        "response_type": "code",
        "client_id": client_id,
        "scope": USER_AUTH_SCOPE,
        "redirect_uri": redirect_uri,
        "state": state,
    }
    auth_url = f"{SPOTIFY_AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"

    print("Open this Spotify authorization URL in a browser:")
    print(auth_url)
    webbrowser.open(auth_url)

    code = receive_authorization_code(redirect_uri, state)
    data = token_request(
        client_id,
        client_secret,
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
        },
    )
    return with_expiry(data)


def get_user_access_token(client_id: str, client_secret: str, redirect_uri: str, token_cache: Path, force_login: bool) -> str:
    token_data = None if force_login else read_token_cache(token_cache)

    if token_data and token_data.get("access_token") and not is_token_expired(token_data):
        return token_data["access_token"]

    if token_data and token_data.get("refresh_token"):
        refreshed = refresh_user_token(client_id, client_secret, token_data["refresh_token"])
        write_token_cache(token_cache, refreshed)
        return refreshed["access_token"]

    authorized = authorize_user(client_id, client_secret, redirect_uri)
    write_token_cache(token_cache, authorized)
    return authorized["access_token"]


def fetch_playlist_tracks(playlist_id: str, token: str) -> list[dict[str, str]]:
    fields = "items(item(id,name,artists(name),external_urls(spotify),type)),next"
    query = urllib.parse.urlencode({"limit": 100, "fields": fields})
    url = f"{SPOTIFY_PLAYLIST_URL.format(playlist_id=playlist_id)}?{query}"
    headers = {"Authorization": f"Bearer {token}"}
    tracks: list[dict[str, str]] = []

    while url:
        data = spotify_request(url, headers=headers)
        for item in data.get("items", []):
            track = item.get("item")
            if not track or track.get("type") != "track":
                continue

            artists = track.get("artists") or []
            artist = clean_text(artists[0].get("name") if artists else "")
            title = clean_text(track.get("name"))
            name = display_name(artist, title)
            if not name:
                continue

            tracks.append(
                {
                    "display_name": name,
                    "artist": artist,
                    "title": title,
                    "spotify_track_id": clean_text(track.get("id")),
                    "spotify_url": clean_text((track.get("external_urls") or {}).get("spotify")),
                    "normalized_display_name": normalize_display_name(name),
                }
            )

        url = data.get("next")

    return tracks


def write_outputs(tracks: list[dict[str, str]], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    txt_path = output_dir / "spotify_playlist_tracks.txt"
    json_path = output_dir / "spotify_playlist_tracks.json"

    txt_path.write_text("\n".join(track["display_name"] for track in tracks) + ("\n" if tracks else ""), encoding="utf-8")
    json_path.write_text(json.dumps(tracks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return txt_path, json_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("playlist", help="Spotify playlist URL, URI, or ID.")
    parser.add_argument(
        "--auth",
        choices=("client", "user"),
        default="client",
        help="Use client credentials for public playlists or user OAuth for private/shared playlists.",
    )
    parser.add_argument(
        "--redirect-uri",
        default=None,
        help="OAuth redirect URI registered in the Spotify app.",
    )
    parser.add_argument(
        "--token-cache",
        type=Path,
        default=DEFAULT_TOKEN_CACHE,
        help="Local cache for user OAuth access and refresh tokens.",
    )
    parser.add_argument("--force-login", action="store_true", help="Ignore cached user OAuth token and log in again.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Directory for generated outputs.")
    args = parser.parse_args()

    load_dotenv()
    client_id = os.environ.get("SPOTIFY_CLIENT_ID", "")
    client_secret = os.environ.get("SPOTIFY_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        parser.error("SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET must be set in .env or the environment.")

    redirect_uri = args.redirect_uri or os.environ.get("SPOTIFY_REDIRECT_URI", DEFAULT_REDIRECT_URI)
    playlist_id = playlist_id_from_input(args.playlist)
    print(f"Fetching Spotify playlist: {playlist_id}")

    if args.auth == "user":
        token = get_user_access_token(client_id, client_secret, redirect_uri, args.token_cache, args.force_login)
    else:
        token = get_client_credentials_token(client_id, client_secret)

    tracks = fetch_playlist_tracks(playlist_id, token)
    txt_path, json_path = write_outputs(tracks, args.output_dir)

    print(f"Fetched {len(tracks)} tracks.")
    print(f"Wrote {txt_path}")
    print(f"Wrote {json_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)
