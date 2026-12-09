"""Offline harness: stub genlayer runtime, load PeerProof.py, drive it."""
import sys, types, json, hashlib, calendar, datetime as _dt, os

WEB = {}
PROMPT_FN = None
CLOCK = {"iso": "2026-12-09T00:00:00"}

class UserError(Exception):
    pass

class _Msg:
    sender_address = "0x" + "a" * 40
    value = 0
    @property
    def datetime(self):
        return CLOCK["iso"]

class _Resp:
    def __init__(self, body, url=None):
        self.body = body
        self.status = 200
        self.url = url

class _Web:
    @staticmethod
    def get(url):
        if url not in WEB:
            raise Exception("unreachable: " + str(url))
        v = WEB[url]
        if isinstance(v, tuple):  # (body, final_url) redirect simulation
            return _Resp(v[0], v[1])
        return _Resp(v, url)

class _Nondet:
    web = _Web()
    @staticmethod
    def exec_prompt(prompt, response_format=None, images=None):
        assert PROMPT_FN is not None, "no jury stub set"
        return PROMPT_FN(prompt, images)

class _Eq:
    @staticmethod
    def strict_eq(fn):
        return fn()

class _Public:
    def write(self, fn):
        return fn
    write.payable = staticmethod(lambda fn: fn)
    def view(self, fn):
        return fn

class _Contract:
    balance = 0

gl = types.ModuleType("genlayer")
gl.contract = types.SimpleNamespace(Contract=_Contract)
gl.public = _Public()
gl.vm = types.SimpleNamespace(UserError=UserError)
gl.message = _Msg()
gl.nondet = _Nondet()
gl.eq_principle = _Eq()
storage = types.ModuleType("genlayer.storage")
class TreeMap(dict):
    pass
storage.TreeMap = TreeMap
gtypes = types.ModuleType("genlayer.types")
gtypes.Address = lambda a: str(a)
gtypes.u256 = int
gtypes.bigint = int
sys.modules["genlayer"] = gl
sys.modules["genlayer.storage"] = storage
sys.modules["genlayer.types"] = gtypes

SRC = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "PeerProof.py")).read()
assert "TreeMap()" not in SRC, "generic storage instantiated in source"
ns = {}
exec(compile(SRC, "PeerProof.py", "exec"), ns)
PeerProof = ns["PeerProof"]
extract = ns["_extract_text"]

A = "0xd2af69bb67d446526661a80a280820599c601ed3"   # author / deployer
B = "0x0bba411375d7074178980e610b5311dd6ed34d74"   # reviewer
C = "0x6fa23bd191266a8680c195ec6a618d2d9d584cab"   # challenger / reviewer 2
OUT = "0x" + "1" * 40

def set_time(unix):
    CLOCK["iso"] = _dt.datetime.utcfromtimestamp(unix).strftime("%Y-%m-%dT%H:%M:%S")

def now_unix():
    s = CLOCK["iso"]
    return calendar.timegm((int(s[0:4]), int(s[5:7]), int(s[8:10]),
                            int(s[11:13]), int(s[14:16]), int(s[17:19])))

def fresh(window=120, coi_ttl=600):
    gl.message.sender_address = A
    c = PeerProof.__new__(PeerProof)
    for f in ("manuscripts", "reviews", "coi", "review_by", "reviews_of",
              "dup_index", "review_hash_index", "credits"):
        setattr(c, f, TreeMap())
    PeerProof.__init__(c, window, coi_ttl)
    return c

def call(c, sender, fn, *args, value=0):
    gl.message.sender_address = sender
    gl.message.value = value
    return fn(*args)

def _snap(c):
    parts = []
    for f in ("manuscripts", "reviews", "coi", "review_by", "reviews_of",
              "dup_index", "review_hash_index", "credits"):
        parts.append(json.dumps(dict(getattr(c, f)), sort_keys=True))
    parts.append(str((int(c.next_mid), int(c.next_rid), int(c.n_manuscripts),
                      int(c.n_reviews), int(c.n_grounded), int(c.n_partial),
                      int(c.n_rejected), int(c.n_challenged), int(c.n_revoked),
                      int(c.n_credits))))
    return "|".join(parts)

def expect_err(c, sender, fn, *args, code, value=0):
    snap = _snap(c)
    try:
        call(c, sender, fn, *args, value=value)
    except UserError as e:
        assert str(e) == code, f"expected {code}, got {e}"
        assert _snap(c) == snap, f"state changed on {code}"
        return
    raise AssertionError(f"expected UserError {code}, call succeeded")

def page(text):
    return ("<html><head><title>t</title><style>x{}</style></head><body><p>"
            + text + "</p><script>evil()</script></body></html>").encode()

def bound_hash(body):
    return hashlib.sha256(extract(body).encode()).hexdigest()

def sha_text(s):
    return hashlib.sha256(s.encode()).hexdigest()
