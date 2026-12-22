"""A fake OpenID Connect provider (the Zitadel of the tests): discovery, authorize, token with PKCE, userinfo,
end_session, the user API of the name sync and the introspection of API tokens. Real HTTP on 127.0.0.1, because the
app calls them server to server.

    idp = FakeIdp(); idp.start()
    idp.next_user = {"sub": "1", "email": "a@example.invalid", "email_verified": True, "name": "A"}
    location = idp.authorize(url)   # what a browser would get back: the redirect to the app's callback
"""
import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


class FakeIdp:
    def __init__(self, client_id="minecraft-access", client_secret="s3cret"):
        self.client_id, self.client_secret = client_id, client_secret
        self.next_user = None
        self.codes = {}
        self.tokens = {}
        self.authorize_requests = []
        self.fail_token = False
        self.wrong_nonce = False
        # the user API v2 (POST /v2/users with inUserIdsQuery), for the name sync: {sub: {"displayName": ...}}
        self.directory = {}
        self.directory_token = "T" * 40
        self.directory_down = False
        # introspection (/oauth/v2/introspect) of the API tokens: token -> answer; unknown tokens are inactive
        self.api_client = ("minecraft-api", "api-s3cret")
        self.api_tokens = {}
        self.introspections = 0
        self.introspection_down = False
        self.srv = None

    @property
    def issuer(self):
        return f"http://127.0.0.1:{self.srv.server_address[1]}"

    def start(self):
        idp = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send_json(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                u = urllib.parse.urlsplit(self.path)
                q = dict(urllib.parse.parse_qsl(u.query))
                if u.path == "/.well-known/openid-configuration":
                    i = idp.issuer
                    return self.send_json(200, {"issuer": i, "authorization_endpoint": i + "/authorize",
                                                "token_endpoint": i + "/token", "userinfo_endpoint": i + "/userinfo",
                                                "end_session_endpoint": i + "/end_session"})
                if u.path == "/authorize":
                    idp.authorize_requests.append(q)
                    if q.get("client_id") != idp.client_id or q.get("code_challenge_method") != "S256":
                        return self.send_json(400, {"error": "invalid_request"})
                    user = idp.next_user
                    if user is None:
                        loc = q["redirect_uri"] + "?" + urllib.parse.urlencode({"error": "access_denied",
                                                                                 "state": q["state"]})
                    else:
                        code = secrets.token_urlsafe(16)
                        idp.codes[code] = {"q": q, "user": user}
                        loc = q["redirect_uri"] + "?" + urllib.parse.urlencode({"code": code, "state": q["state"]})
                    self.send_response(302)
                    self.send_header("Location", loc)
                    self.end_headers()
                    return
                if u.path == "/end_session":
                    self.send_response(302)
                    self.send_header("Location", q.get("post_logout_redirect_uri") or "/")
                    self.end_headers()
                    return
                if u.path == "/_test/user":
                    # browser tests only: who the next sign-in is (the real Zitadel asks the person)
                    idp.next_user = {"sub": q["sub"], "email": q["email"], "email_verified": True,
                                     "name": q.get("name") or q["sub"]}
                    return self.send_json(200, {"ok": True})
                if u.path == "/userinfo":
                    tok = self.headers.get("Authorization", "").removeprefix("Bearer ")
                    user = idp.tokens.get(tok)
                    if not user:
                        return self.send_json(401, {"error": "invalid_token"})
                    return self.send_json(200, user)
                self.send_json(404, {})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n).decode()
                if self.path == "/v2/users":
                    if idp.directory_down:
                        return self.send_json(503, {"message": "down"})
                    if self.headers.get("Authorization") != "Bearer " + idp.directory_token:
                        return self.send_json(401, {"message": "unauthenticated"})
                    q = json.loads(raw)
                    ids = q["queries"][0]["inUserIdsQuery"]["userIds"]
                    found = [{"userId": i, "username": i + "@example.invalid",
                              "human": {"profile": {"displayName": idp.directory[i]}}}
                             for i in ids if i in idp.directory]
                    return self.send_json(200, {"details": {"totalResult": str(len(found))}, "result": found})
                form = dict(urllib.parse.parse_qsl(raw))
                if self.path == "/oauth/v2/introspect":
                    idp.introspections += 1
                    if idp.introspection_down:
                        return self.send_json(503, {})
                    want = "Basic " + base64.b64encode(":".join(idp.api_client).encode()).decode()
                    if self.headers.get("Authorization", "") != want:
                        return self.send_json(401, {"error": "invalid_client"})
                    data = dict(idp.api_tokens.get(form.get("token"), {"active": False}))
                    if data.get("active"):
                        data.setdefault("iss", idp.issuer)
                    return self.send_json(200, data)
                if self.path != "/token":
                    return self.send_json(404, {})
                auth = self.headers.get("Authorization", "")
                want = "Basic " + base64.b64encode(f"{idp.client_id}:{idp.client_secret}".encode()).decode()
                if auth != want or idp.fail_token:
                    return self.send_json(401, {"error": "invalid_client"})
                c = idp.codes.pop(form.get("code"), None)
                if not c or form.get("redirect_uri") != c["q"]["redirect_uri"]:
                    return self.send_json(400, {"error": "invalid_grant"})
                if b64(hashlib.sha256(form.get("code_verifier", "").encode()).digest()) != c["q"]["code_challenge"]:
                    return self.send_json(400, {"error": "invalid_grant", "error_description": "pkce"})
                access = secrets.token_urlsafe(16)
                idp.tokens[access] = c["user"]
                claims = {"iss": idp.issuer, "aud": [idp.client_id], "sub": c["user"]["sub"],
                          "exp": int(time.time()) + 300, "iat": int(time.time()),
                          "nonce": "x" if idp.wrong_nonce else c["q"]["nonce"]}
                id_token = ".".join([b64(b'{"alg":"RS256"}'), b64(json.dumps(claims).encode()), b64(b"sig")])
                self.send_json(200, {"access_token": access, "id_token": id_token, "token_type": "Bearer"})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.srv.shutdown()

    def authorize(self, url):
        """Follows the authorize URL like a browser would; returns the Location back to the app."""
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        try:
            urllib.request.build_opener(NoRedirect).open(url)
        except urllib.error.HTTPError as e:
            if e.code == 302:
                return e.headers["Location"]
            raise
        raise AssertionError("no redirect from authorize")
