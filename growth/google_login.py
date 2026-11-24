import base64
import hashlib
import hmac
import json
import secrets
import time
from http.cookies import CookieError, SimpleCookie
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class GoogleLogin:
    def __init__(self, store, origin, client_id, client_secret):
        self.store, self.origin = store, origin
        self.client_id, self.client_secret = client_id, client_secret
        self.callback = origin + "/auth/google/callback"
        self.secure = origin.startswith("https://")
        self.flow_cookie = "__Host-rfq-flow" if self.secure else "rfq-flow"
        self.session_cookie = "__Host-rfq-session" if self.secure else "rfq-session"
        with store.connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS login_tokens (
                         key TEXT PRIMARY KEY, kind TEXT NOT NULL, body TEXT NOT NULL, expires INTEGER NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS google_buyers (
                         subject TEXT PRIMARY KEY, email TEXT NOT NULL,
                         created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                         last_login TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")

    def cookie(self, name, token, age):
        cookie = f"{name}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}"
        return cookie + ("; Secure" if self.secure else "")

    def token_from(self, header, name):
        try:
            cookie = SimpleCookie(header).get(name)
            value = cookie.value if cookie else ""
        except CookieError:
            return ""
        return value if 32 <= len(value) <= 150 and value.isascii() else ""

    def put(self, kind, body, expires):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.store.connection() as db:
            db.execute("DELETE FROM login_tokens WHERE expires<=?", (now,))
            db.execute("INSERT INTO login_tokens VALUES (?,?,?,?)",
                       (digest(token), kind, json.dumps(body), now + expires))
        return token

    def lookup(self, token, kind, consume=False):
        if not token:
            return None
        with self.store.connection() as db:
            if consume:
                db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT body FROM login_tokens WHERE key=? AND kind=? AND expires>?",
                             (digest(token),kind,int(time.time()))).fetchone()
            if consume and row:
                db.execute("DELETE FROM login_tokens WHERE key=?", (digest(token),))
        return json.loads(row["body"]) if row else None

    def start(self, destination):
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        body = dict(nonce=secrets.token_urlsafe(32), destination=destination, verifier=verifier)
        state = self.put("flow", body, 600)
        params = dict(client_id=self.client_id,redirect_uri=self.callback,response_type="code",scope="openid email",
                      state=state,nonce=body["nonce"],code_challenge=challenge,code_challenge_method="S256")
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params), self.cookie(self.flow_cookie,state,600)

    def complete(self, headers, args):
        state = args.get("state", "")
        token = self.token_from(headers, self.flow_cookie)
        if not token or not state.isascii() or not hmac.compare_digest(token,state):
            raise ValueError("Invalid login state")
        flow = self.lookup(token,"flow",consume=True)
        if not flow or not args.get("code") or args.get("error"):
            raise ValueError("Login was interrupted")
        email, subject = self.verified_identity(args["code"],flow)
        with self.store.connection() as db:
            db.execute(
                """INSERT INTO google_buyers(subject,email) VALUES (?,?)
                   ON CONFLICT(subject) DO UPDATE SET email=excluded.email,last_login=CURRENT_TIMESTAMP""",
                (subject,email),
            )
        session = self.put("session", dict(email=email,subject=subject), 1800)
        return flow["destination"], self.cookie(self.session_cookie,session,1800)

    def verified_identity(self, code, flow):
        from google.auth.transport.requests import Request as GoogleRequest
        from google.oauth2.id_token import verify_oauth2_token
        body = urlencode(dict(code=code, client_id=self.client_id,client_secret=self.client_secret,
                              redirect_uri=self.callback,grant_type="authorization_code",code_verifier=flow["verifier"])).encode()
        request = Request("https://oauth2.googleapis.com/token", data=body)
        with urlopen(request,timeout=8) as response:
            token = json.loads(response.read(131072))["id_token"]

        transport = GoogleRequest()
        def request_with_timeout(*args, **kwargs):
            return transport(*args, **dict(kwargs,timeout=8))

        claims = verify_oauth2_token(token, request_with_timeout, self.client_id)
        if (claims.get("nonce") != flow["nonce"] or claims.get("email_verified") is not True
                or not claims.get("email") or not claims.get("sub")):
            raise ValueError("Invalid verified identity")
        return claims["email"], claims["sub"]

    def session(self, header):
        return self.lookup(self.token_from(header,self.session_cookie), "session")

    def logout(self, header):
        self.lookup(self.token_from(header,self.session_cookie), "session", consume=True)
        return self.cookie(self.session_cookie,"",0)
