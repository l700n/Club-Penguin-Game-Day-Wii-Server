import base64
import binascii
import hashlib
import hmac
import json
import os
import secrets
import string
import threading
import time
from urllib.parse import parse_qs

from cryptography.fernet import Fernet, InvalidToken

ACCOUNTS_FILE = "accounts.json"   # encrypted
KEY_FILE = "accounts.key"
USERID_FILE = "userid.txt"
STRICT_PASSWORD = True
DEBUG = False
CHARS = string.ascii_letters + string.digits
tokens = {}
LOCK = threading.RLock()


def set_debug(value):
    global DEBUG
    DEBUG = bool(value)


def log(text):
    print(text, flush=True)


def dlog(text):
    """debug mode"""
    if DEBUG:
        print(text, flush=True)


def _fernet():
    if not os.path.exists(KEY_FILE):
        with open(KEY_FILE, "wb") as f:
            f.write(Fernet.generate_key())
        try:
            os.chmod(KEY_FILE, 0o600)
        except OSError:
            pass
    with open(KEY_FILE, "rb") as f:
        return Fernet(f.read().strip())


def load_accounts():
    try:
        with open(ACCOUNTS_FILE, "rb") as f:
            data = f.read()
    except OSError:
        return {}
    if not data.strip():
        return {}
    try:
        return json.loads(_fernet().decrypt(data).decode("utf-8"))
    except InvalidToken:
        raise RuntimeError(
            f"Cannot decrypt {ACCOUNTS_FILE}: wrong or missing {KEY_FILE}????? "
            "Refusing to continue so the accounts are not overwritten.")


def save_accounts(acc):
    tmp = ACCOUNTS_FILE + ".tmp"
    token = _fernet().encrypt(json.dumps(acc, indent=2).encode("utf-8"))
    with open(tmp, "wb") as f:
        f.write(token)
    os.replace(tmp, ACCOUNTS_FILE)


def hash_pw(password, salt=None):
    salt = salt or os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return {"salt": salt.hex(), "hash": h.hex()}


def check_pw(acc, password):
    calc = hash_pw(password, bytes.fromhex(acc["pw"]["salt"]))["hash"]
    return hmac.compare_digest(calc, acc["pw"]["hash"])


def ints(text):
    out = []
    for p in (text or "").split("_"):
        try:
            out.append(int(p))
        except ValueError:
            out.append(0)
    return out


def merge_max(old, new):
    n = max(len(old), len(new))
    old = old + [0] * (n - len(old))
    new = new + [0] * (n - len(new))
    return [max(a, b) for a, b in zip(old, new)]


def rand_str(n):
    return "".join(secrets.choice(CHARS) for _ in range(n))


def next_userid():
    with LOCK:
        try:
            with open(USERID_FILE, encoding="utf-8") as f:
                n = int(f.read().strip())
        except (OSError, ValueError):
            n = 2
        with open(USERID_FILE, "w", encoding="utf-8") as f:
            f.write(str(n + 1))
        return n


def decode_value(v):
    s = v.replace("*", "=").replace("?", "/").replace(">", "+").replace("-", "/")
    try:
        raw = base64.b64decode(s)
    except (binascii.Error, ValueError):
        return v
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.hex()


def encode_dict(d):
    parts = []
    for k, v in d.items():
        b = base64.b64encode(str(v).encode()).decode().replace("=", "*")
        parts.append(f"{k}={b}")
    return ("&".join(parts) + "\r\n").encode()


def handle_ac(raw):
    post = {k: decode_value(v[0]) for k, v in parse_qs(raw, keep_blank_values=True).items()}
    for k, v in post.items():
        if "pass" in k.lower():
            continue
        dlog(f"  {k} = {v}")
    action = post.get("action", "").lower()

    if action == "login":
        token = "NDS" + rand_str(80)
        tokens[token] = post
        ret = {"retry": "0", "returncd": "001", "locator": "gamespy.com",
               "challenge": rand_str(8), "token": token}
    elif action == "acctcreate":
        ret = {"retry": "0", "returncd": "002",
               "userid": f"{next_userid():013d}"}
    elif action == "svcloc":
        ret = {"retry": "0", "returncd": "007", "statusdata": "Y"}
        if "svc" in post:
            token = "NDS" + rand_str(80)
            tokens[token] = post
            ret["svchost"] = "console.clubpenguin.com"
            ret["servicetoken"] = token
    else:
        dlog(f"  (unknown ac action: {action!r})")
        ret = {}

    ret["datetime"] = time.strftime("%Y%m%d%H%M%S")
    dlog(f"  -> reply: {ret}")
    return encode_dict(ret)


def handle_pr(raw):
    post = {k: decode_value(v[0]) for k, v in parse_qs(raw, keep_blank_values=True).items()}
    words = len(post.get("words", "").split("\t"))
    zeros = "0" * words
    ret = {"prwords": zeros, "returncd": "000",
           "datetime": time.strftime("%Y%m%d%H%M%S")}
    for letter in "ACEJKP":
        ret["prwords" + letter] = zeros
    return encode_dict(ret)


def handle_submit(raw):
    with LOCK:
        return _handle_submit(raw)


def _handle_submit(raw):
    post = {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}
    for k, v in post.items():
        if "pass" in k.lower():
            continue
        dlog(f"  {k} = {v}")
    rid = post.get("RequestID")
    password = post.get("Password", "")
    user = post.get("Username", "").strip().lower()
    if not user:
        return b"ID_ERROR"
    accounts = load_accounts()
    acc = accounts.get(user)
    bad_pw = (acc is not None and not check_pw(acc, password))
    if bad_pw:
        dlog(f"  wrong password for {user!r}")
    if bad_pw and STRICT_PASSWORD and rid in ("10", "1", "5"):
        body = "ID_ERROR"
    elif rid == "10":
        if acc is None:
            acc = {"pw": hash_pw(password), "coins": 0,
                   "items": [0] * 38, "hiscores": [], "progression": [],
                   "achievements": [], "grant_items": [0] * 38}
            accounts[user] = acc
            dlog(f"  new account created: {user!r}")
        acc["items"] = merge_max(acc["items"], ints(post.get("ItemData")))
        acc["hiscores"] = merge_max(acc["hiscores"], ints(post.get("HiScoreData")))
        acc["progression"] = merge_max(acc["progression"], ints(post.get("ProgressionData")))
        acc["achievements"] = merge_max(acc["achievements"], ints(post.get("AchievementData")))
        save_accounts(accounts)
        grant = (acc.get("grant_items") or [0] * 38)[:38]
        grant += [0] * (38 - len(grant))
        owned = [1 if (a or b) else 0 for a, b in zip((acc["items"] + [0] * 38)[:38], grant)]
        colour = int(acc.get("colour", 1))
        body = "_".join([str(colour)] + [str(x) for x in owned] + ["1"] * 20)
        dlog(f"  items owned on account: {sum(owned)}")
    elif rid == "1":
        try:
            amount = int(post.get("Amount", "0"))
        except ValueError:
            amount = 0
        if acc is None:
            dlog(f"  WARNING: coin upload for unknown account {user!r}")
            body = str(amount)
        else:
            acc["coins"] = acc.get("coins", 0) + amount
            save_accounts(accounts)
            dlog(f"  account {user!r} now has {acc['coins']} online coins")
            body = str(amount)
    else:
        body = "1"
        dlog(f"  UNKNOWN/UNTESTED RequestID {rid}: replying 1 (saved to unknown_requests.log)")
        with open("unknown_requests.log", "a", encoding="utf-8") as f:
            safe = {k: v[:200] for k, v in post.items() if "pass" not in k.lower()}
            f.write(f"RequestID={rid} fields={safe}\n")
    dlog(f"  RequestID={rid} -> reply: {body}")
    return body.encode()
