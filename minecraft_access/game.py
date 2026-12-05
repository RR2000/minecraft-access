"""Minecraft side: names, offline UUIDs, the signed game links, game passwords in the LibreLogin BCrypt format."""
import base64
import hashlib
import hmac
import json
import os
import re
import time
import uuid

import bcrypt

# Java names, and Bedrock ones as Floodgate makes them: its username-prefix "." + the gamertag (spaces as "_"), 16
# characters in all. A Java client can never use a name with the prefix.
NAME_RE = re.compile(r"^(?:[A-Za-z0-9_]{3,16}|\.[A-Za-z0-9_]{1,15})$")
BEDROCK_PREFIX = "."
# The code a Bedrock player types on /code instead of clicking the link (minecraft-gate LinkCodes): 8 characters
# without look-alikes (no 0 O 1 I L U), about 39 bits, for 10 minutes at most and once.
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_RE = re.compile(r"^[" + CODE_ALPHABET + r"]{8}$")
CODE_TTL = 10 * 60
WORLD_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
LINK_TTL = 15 * 60
PASSWORD_MIN = 8
PASSWORD_MAX_BYTES = 71        # BCrypt 2a: 72 bytes including the final NUL that LibreLogin's hasher adds
BCRYPT_COST = 10               # the cost LibreLogin uses itself


def valid_name(name):
    return isinstance(name, str) and bool(NAME_RE.match(name))


def is_bedrock(name):
    return isinstance(name, str) and name.startswith(BEDROCK_PREFIX)


def plain_name(name):
    """The name without the Bedrock prefix: what the offensive-name check reads."""
    return name[len(BEDROCK_PREFIX):] if is_bedrock(name) else name


def normal_code(text):
    """What was typed, as the plugin made it: capitals, without spaces and dashes (K7M2-qx4p -> K7M2QX4P)."""
    return "".join(ch for ch in str(text or "")[:40].upper() if ch.isalnum())


def code_hash(key, code):
    return hmac.new(key.encode(), b"code:" + code.encode(), hashlib.sha256).digest()


def offline_uuid(name):
    """UUID of an offline (CRACKED) player: Java's UUID.nameUUIDFromBytes(("OfflinePlayer:" + name) in UTF-8)."""
    return uuid.UUID(bytes=hashlib.md5(("OfflinePlayer:" + name).encode()).digest(), version=3)  # noqa: S324 - Java's name UUID, not security


def b64e(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def b64d(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ------------------------------------------------------------------------------------------- game links (plugin)
def make_link_token(key, name, premium, player_uuid=None, exp=None):
    """What the plugin does (README, "Game link"); here for the tests and for the docs."""
    payload = {"n": name, "p": 1 if premium else 0, "u": str(player_uuid or offline_uuid(name)),
               "e": int(exp if exp is not None else time.time() + LINK_TTL), "r": b64e(os.urandom(9))}
    body = b64e(json.dumps(payload, separators=(",", ":")).encode())
    sig = b64e(hmac.new(key.encode(), ("v1." + body).encode(), hashlib.sha256).digest())
    return f"v1.{body}.{sig}"


def read_link_token(key, token, now=None):
    """Returns (claims, None) or (None, reason). reason: invalid | expired."""
    now = time.time() if now is None else now
    if not isinstance(token, str) or len(token) > 400:
        return None, "invalid"
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "v1":
        return None, "invalid"
    want = b64e(hmac.new(key.encode(), ("v1." + parts[1]).encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(want, parts[2]):
        return None, "invalid"
    try:
        c = json.loads(b64d(parts[1]))
        name, premium, puuid, exp = c["n"], c["p"], c["u"], int(c["e"])
    except (ValueError, KeyError, TypeError):
        return None, "invalid"
    if not valid_name(name) or premium not in (0, 1, True, False):
        return None, "invalid"
    try:
        if uuid.UUID(str(puuid)) != offline_uuid(name):
            return None, "invalid"
    except ValueError:
        return None, "invalid"
    if exp > now + LINK_TTL + 60:          # the plugin may not hand out links longer than 15 minutes
        return None, "invalid"
    if exp < now:
        return None, "expired"
    return {"name": name, "premium": bool(premium), "uuid": offline_uuid(name), "exp": exp}, None


def link_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


# ------------------------------------------------------------------------------------------- our own signed links
def _purpose_key(secret, purpose):
    return hmac.new(secret.encode(), b"minecraft-access:" + purpose.encode(), hashlib.sha256).digest()


def sign(secret, purpose, data, ttl):
    """Short signed token for links we send by mail (decisions, password resets). Not encrypted: no secrets inside."""
    data = dict(data, e=int(time.time() + ttl))
    body = b64e(json.dumps(data, separators=(",", ":")).encode())
    sig = b64e(hmac.new(_purpose_key(secret, purpose), body.encode(), hashlib.sha256).digest()[:24])
    return f"{body}.{sig}"


def unsign(secret, purpose, token):
    """Returns (data, None) or (None, invalid|expired)."""
    if not isinstance(token, str) or len(token) > 600 or token.count(".") != 1:
        return None, "invalid"
    body, sig = token.split(".")
    want = b64e(hmac.new(_purpose_key(secret, purpose), body.encode(), hashlib.sha256).digest()[:24])
    if not hmac.compare_digest(want, sig):
        return None, "invalid"
    try:
        data = json.loads(b64d(body))
        exp = int(data.pop("e"))
    except (ValueError, KeyError, TypeError):
        return None, "invalid"
    if exp < time.time():
        return None, "expired"
    return data, None


# ------------------------------------------------------------------------------------------- game passwords
def password_problem(pw, name):
    """None if the game password is acceptable, otherwise a text key."""
    if not isinstance(pw, str) or len(pw) < PASSWORD_MIN:
        return "pw_short"
    if len(pw.encode()) > PASSWORD_MAX_BYTES:
        return "pw_long"
    if any(ch.isspace() for ch in pw):
        return "pw_space"
    if pw.lower() == name.lower():
        return "pw_name"
    return None


def hash_password(pw):
    """BCrypt version 2a, cost 10: exactly what LibreLogin's BCrypt-2A provider produces and checks."""
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=BCRYPT_COST, prefix=b"2a")).decode()


def check_password(pw, hashed):
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def librelogin_fields(hashed):
    """The three LibreLogin columns for a raw "$2a$10$<22 salt><31 hash>" (CryptoUtil.convertFromBCryptRaw):
    algo "BCrypt-2A", salt the 22 characters, hash "<cost>$<31 characters>"."""
    if not hashed:
        return None
    _, version, cost, rest = hashed.split("$")
    return {"algo": "BCrypt-" + version.upper(), "salt": rest[:22], "hash": f"{cost}${rest[22:]}"}
