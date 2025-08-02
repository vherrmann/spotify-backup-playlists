import requests
import random
import urllib.parse
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import os
from datetime import datetime
import json

API_URL = "https://api.spotify.com/v1"
ACCOUNTS_URL = "https://accounts.spotify.com"


def get_response(response):
    if response.status_code == 200:
        return response.json()
    else:
        raise Exception(
            f"API request failed with status code {response.status_code}: {response.text}"
        )


class Box:
    data = None


def callbackHandlerFactory(codeBx, stateBx):
    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/callback"):
                query = urllib.parse.parse_qs(self.path.removeprefix("/callback?"))
                codeBx.data = query.get("code", [None])[0]
                stateBx.data = query.get("state", [None])[0]

                if codeBx.data and stateBx.data:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(
                        b"Authorization successful. You can close this window."
                    )
                    threading.Thread(target=self.server.shutdown).start()
                else:
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b"Invalid request.")
            else:
                self.send_response(404)
                self.end_headers()

    return CallbackHandler


def authenticate(client_id, client_secret):
    scope = "playlist-read-private user-library-read"
    initState = "".join(
        random.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(16)
    )
    redirect_uri = "http://127.0.0.1:9876/callback"
    args = {
        "response_type": "code",
        "client_id": client_id,
        "scope": scope,
        "state": initState,
        "redirect_uri": redirect_uri,
    }

    webbrowser.open(
        f"{ACCOUNTS_URL}/authorize?"
        + urllib.parse.urlencode(args, quote_via=urllib.parse.quote_plus)
    )

    server_address = ("", 9876)
    codeBx = Box()
    stateBx = Box()
    httpd = HTTPServer(server_address, callbackHandlerFactory(codeBx, stateBx))
    httpd.serve_forever()
    code = codeBx.data
    state = stateBx.data

    if not code or not state:
        raise Exception("Authorization failed. Please try again.")
    response = requests.post(
        f"{ACCOUNTS_URL}/api/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
        },
        auth=(client_id, client_secret),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if response.status_code != 200:
        raise Exception(
            f"Failed to obtain access token: {response.status_code} {response.text}"
        )
    access_token = response.json().get("access_token")
    if not access_token:
        raise Exception("Access token not found in the response.")
    return access_token


class API:
    def __init__(self, access_token):
        self.access_token = access_token

    def get(self, endpoint, **kwargs):
        query = urllib.parse.urlencode(kwargs, quote_via=urllib.parse.quote_plus)
        response = requests.get(
            API_URL + "/" + endpoint + (f"?{query}" if query else ""),
            headers={"Authorization": f"Bearer {self.access_token}"},
        )
        return get_response(response)

    def get_all(self, endpoint, delta=50, **kwargs):
        data = []
        while True:
            response = api.get(endpoint, limit=delta, offset=len(data))
            data.extend(response.get("items", []))
            if not response.get("next"):
                break
        return data


if __name__ == "__main__":
    client_id = os.getenv("SPOTIFY_CLIENT_ID")
    client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")

    access_token = authenticate(client_id, client_secret)
    api = API(access_token)

    user_profile = api.get("me")
    user_id = user_profile["id"]

    res = {}
    liked_songs = api.get_all("me/tracks")
    res["liked_songs"] = {"name": "Liked Songs", "tracks": liked_songs}

    all_playlists = api.get_all("me/playlists")
    user_playlists = list(filter(lambda p: p["owner"]["id"] == user_id, all_playlists))
    for playlist in user_playlists:
        playlist_id = playlist["id"]
        playlist_tracks = api.get_all(f"playlists/{playlist_id}/tracks")
        playlist["tracks"] = playlist_tracks
        res[playlist_id] = {
            "name": playlist["name"],
            "tracks": playlist_tracks,
        }

    with open(f"playlists_detailed_{datetime.now()}.json", "w") as f:
        json.dump(res, f, indent=4)

    resShort = {}
    for playlist_id, playlist in res.items():
        resShort[playlist_id] = {
            "name": playlist["name"],
            "tracks": [
                {
                    "name": track["track"]["name"],
                    "artists": [artist["name"] for artist in track["track"]["artists"]],
                    "album": track["track"]["album"]["name"],
                    "duration_ms": track["track"]["duration_ms"],
                    "release_date": track["track"]["album"]["release_date"],
                    "popularity": track["track"]["popularity"],
                }
                for track in playlist["tracks"]
            ],
        }

    with open(f"playlists_short_{datetime.now()}.json", "w") as f:
        json.dump(resShort, f, indent=4)
