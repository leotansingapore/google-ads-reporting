#!/usr/bin/env python3
"""
One-time OAuth2 setup for Google Ads API.

Run this script once to generate a refresh token.
Copy the printed token into your .env as GOOGLE_ADS_REFRESH_TOKEN.

Usage:
    python setup_auth.py
"""

import os
import json
import urllib.parse
import urllib.request
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.getenv("GOOGLE_ADS_CLIENT_ID")
CLIENT_SECRET = os.getenv("GOOGLE_ADS_CLIENT_SECRET")
SCOPE = "https://www.googleapis.com/auth/adwords"
REDIRECT_URI = "http://localhost:8765/callback"
AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"

auth_code = None


class CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        global auth_code
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        if "code" in params:
            auth_code = params["code"][0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<h2>Authorization successful. You can close this tab.</h2>")
        else:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"<h2>No code received. Try again.</h2>")

    def log_message(self, format, *args):
        pass


def main():
    if not CLIENT_ID or not CLIENT_SECRET:
        print("ERROR: GOOGLE_ADS_CLIENT_ID and GOOGLE_ADS_CLIENT_SECRET must be set in .env")
        raise SystemExit(1)

    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
    }
    auth_url = AUTH_URI + "?" + urllib.parse.urlencode(params)

    print("\n--- Google Ads OAuth2 Setup ---\n")
    print("Opening your browser for Google sign-in...")
    print("Sign in with the Google account that owns the MCC.\n")
    webbrowser.open(auth_url)

    server = HTTPServer(("localhost", 8765), CallbackHandler)
    server.handle_request()

    if not auth_code:
        print("ERROR: Did not receive authorization code.")
        raise SystemExit(1)

    data = urllib.parse.urlencode({
        "code": auth_code,
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
    }).encode("utf-8")

    req = urllib.request.Request(TOKEN_URI, data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")

    try:
        with urllib.request.urlopen(req) as resp:
            tokens = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        print(f"\nERROR: Token exchange failed ({e.code}): {body}")
        raise SystemExit(1)

    refresh_token = tokens.get("refresh_token")
    if not refresh_token:
        print("\nERROR: No refresh_token in response.")
        print("Full response:", json.dumps(tokens, indent=2))
        raise SystemExit(1)

    print("\n--- Success! ---\n")
    print("Add this to your .env file:\n")
    print(f"GOOGLE_ADS_REFRESH_TOKEN={refresh_token}\n")


if __name__ == "__main__":
    main()
