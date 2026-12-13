"""PeerProof offline negative + lifecycle suite. Run: python3 test_offline.py"""
import json, sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H

PASS = []
def ok(name):
    PASS.append(name); print("PASS", name)

M_URL = "https://example.org/manuscript-v1.html"
R_URL = "https://example.org/review-grounded.html"
R2_URL = "https://example.org/review-fabricated.html"
X_URL = "https://example.org/counter-weak.html"
X2_URL = "https://example.org/counter-strong.html"
RUBRIC = "Grounding rubric: every material claim about sections, methods, numbers or results must appear in the manuscript text."
COI_TEXT = "I have no conflict of interest with the authors."
COI = H.sha_text(COI_TEXT)

def setup():
    H.WEB.clear()
    H.WEB[M_URL] = H.page("Manuscript. Methods: we surveyed 120 clinics. Results: response rate was 62 percent. Conclusion: reminders help.")
    H.WEB[R_URL] = H.page("Review. The Methods surveyed 120 clinics and Results report a 62 percent response rate. The conclusion that reminders help follows.")
    H.WEB[R2_URL] = H.page("Review. Section 9 proves a 99 percent cure rate in 5000 patients, as the manuscript states.")
    H.WEB[X_URL] = H.page("Counter note. I personally dislike this review style.")
    H.WEB[X2_URL] = H.page("Counter evidence. The manuscript contains no Section 9 and no cure rate; the review invented both.")
    H.set_time(1765324800)
    return H.fresh(120)

def register(c, sender=H.A, version="v1", h=None):
    return H.call(c, sender, c.register_manuscript, "Clinic reminders study",
                  M_URL, version, h or H.bound_hash(H.WEB[M_URL]), RUBRIC, "health,methods")

def jury(verdict, reason, flag="NONE"):
    H.PROMPT_FN = lambda prompt, images=None: {"verdict": verdict, "reason_code": reason, "injection_flag": flag}

# 1. registration binding + duplicate + bad inputs
c = setup()
H.expect_err(c, H.A, c.register_manuscript, "T", M_URL, "v1", "0" * 64, RUBRIC, "x", code="EVIDENCE_MISMATCH")
H.expect_err(c, H.A, c.register_manuscript, "T", "http://example.org/m.html", "v1", H.bound_hash(H.WEB[M_URL]), RUBRIC, "x", code="BAD_URL")
H.expect_err(c, H.A, c.register_manuscript, "T", M_URL, "v1", "zz", RUBRIC, "x", code="BAD_HASH")
H.expect_err(c, H.A, c.register_manuscript, "T", "https://example.org/missing.html", "v1", H.bound_hash(H.WEB[M_URL]), RUBRIC, "x", code="FETCH_FAILED")
mid = register(c)
assert mid == "1"
m = json.loads(H.call(c, H.OUT, c.get_manuscript, 1))
assert m["rubric_hash"] == H.sha_text(RUBRIC) and m["version"] == "v1"
assert m["manuscript_hash"] == H.bound_hash(H.WEB[M_URL])
H.expect_err(c, H.B, c.register_manuscript, "Copy", M_URL, "v1", H.bound_hash(H.WEB[M_URL]), RUBRIC, "x", code="DUPLICATE_MANUSCRIPT")
# same hash, new version is a distinct binding
assert register(c, version="v2") == "2"
H.expect_err(c, H.A, c.register_manuscript, "T", M_URL, "v3", H.bound_hash(H.WEB[M_URL]), RUBRIC, "x", code="BAD_AMOUNT", value=1)
ok("registration: URL+version+hash binding, rubric hash, duplicate, value gate")

# 2. COI before review, self-review, one review per wallet
c = setup(); register(c)
H.expect_err(c, H.A, c.commit_coi, 1, COI, code="SELF_REVIEW")
H.expect_err(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT, code="COI_MISSING")
H.expect_err(c, H.B, c.commit_coi, 1, "nope", code="BAD_HASH")
H.expect_err(c, H.B, c.commit_coi, 99, COI, code="MANUSCRIPT_NOT_FOUND")
H.call(c, H.B, c.commit_coi, 1, COI)
H.expect_err(c, H.B, c.commit_coi, 1, H.sha_text("changed"), code="COI_ALREADY_COMMITTED")
H.expect_err(c, H.A, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT, code="SELF_REVIEW")
H.expect_err(c, H.B, c.submit_review, 1, R_URL, "0" * 64, COI_TEXT, code="EVIDENCE_MISMATCH")
rid = H.call(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT)
assert rid == "1"
H.expect_err(c, H.B, c.submit_review, 1, R2_URL, H.bound_hash(H.WEB[R2_URL]), COI_TEXT, code="DUPLICATE_REVIEW")
coi = json.loads(H.call(c, H.OUT, c.get_coi, 1, H.B))
assert coi["coi_hash"] == COI
ok("COI commit-before-review, immutable COI, self-review + duplicate gates")

# 3. grounding assessment: outsider gate, malformed jury, GROUNDED pending
jury("GROUNDED", "CLAIMS_UNSUPPORTED")  # inconsistent pair
H.expect_err(c, H.B, c.assess_review, 1, code="JURY_MALFORMED")
jury(" grounded ", "all_claims_grounded")  # normalization inside jury fn
out = H.call(c, H.B, c.assess_review, 1)
assert out.startswith("GROUNDED"), out
r = json.loads(H.call(c, H.OUT, c.get_review, 1))
assert r["status"] == "GROUNDED_PENDING_CHALLENGE" and r["credit"] == "0"
assert H.call(c, H.OUT, c.get_credits, H.B) == "0"  # no credit before window
H.expect_err(c, H.B, c.assess_review, 1, code="BAD_STATE")
ok("assess: anyone triggers, malformed/inconsistent jury fails closed, GROUNDED pending")

# 4. credit only grounded+unflagged: early finalize + wrong wallet refuse
H.expect_err(c, H.B, c.finalize_credit, 1, code="CHALLENGE_OPEN")
H.expect_err(c, H.C, c.finalize_credit, 1, code="NOT_REVIEWER")
H.set_time(H.now_unix() + 121)
H.expect_err(c, H.C, c.challenge_review, 1, X_URL, H.bound_hash(H.WEB[X_URL]), "too late", code="CHALLENGE_CLOSED")
out = H.call(c, H.B, c.finalize_credit, 1)
assert out.startswith("CREDITED"), out
assert H.call(c, H.OUT, c.get_credits, H.B) == "1"
H.expect_err(c, H.B, c.finalize_credit, 1, code="BAD_STATE")  # no double credit
ok("finalize after unflagged window mints exactly one credit")

# 5. challenge path: weak counter-evidence -> UPHELD -> credited
c = setup(); register(c)
H.call(c, H.B, c.commit_coi, 1, COI)
H.call(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT)
jury("GROUNDED", "ALL_CLAIMS_GROUNDED"); H.call(c, H.A, c.assess_review, 1)
H.expect_err(c, H.B, c.challenge_review, 1, X_URL, H.bound_hash(H.WEB[X_URL]), "self", code="SELF_CHALLENGE")
H.expect_err(c, H.C, c.challenge_review, 1, X_URL, "0" * 64, "bad hash", code="EVIDENCE_MISMATCH")
H.call(c, H.C, c.challenge_review, 1, X_URL, H.bound_hash(H.WEB[X_URL]), "Review is ungrounded.")
H.expect_err(c, H.OUT, c.challenge_review, 1, X_URL, H.bound_hash(H.WEB[X_URL]), "second", code="CHALLENGE_EXISTS")
H.expect_err(c, H.B, c.finalize_credit, 1, code="BAD_STATE")  # frozen while challenged
jury("UPHELD", "COUNTER_EVIDENCE_INSUFFICIENT")
out = H.call(c, H.C, c.resolve_challenge, 1)
assert out.startswith("UPHELD_CREDITED"), out
assert H.call(c, H.OUT, c.get_credits, H.B) == "1"
ok("public challenge freezes credit; consensus UPHELD mints")

# 6. challenge path: strong counter-evidence -> REVOKED, zero credit, no admin revoke
c = setup(); register(c)
H.call(c, H.B, c.commit_coi, 1, COI)
H.call(c, H.B, c.submit_review, 1, R2_URL, H.bound_hash(H.WEB[R2_URL]), COI_TEXT)
jury("GROUNDED", "ALL_CLAIMS_GROUNDED"); H.call(c, H.B, c.assess_review, 1)
H.call(c, H.C, c.challenge_review, 1, X2_URL, H.bound_hash(H.WEB[X2_URL]), "Invented Section 9.")
jury("REVOKED", "UNGROUNDED_PROVEN")
out = H.call(c, H.A, c.resolve_challenge, 1)
assert out.startswith("REVOKED"), out
assert H.call(c, H.OUT, c.get_credits, H.B) == "0"
r = json.loads(H.call(c, H.OUT, c.get_review, 1))
assert r["status"] == "REVOKED" and r["credit"] == "0"
assert not hasattr(c, "revoke") and not hasattr(c, "revoke_credit")
ok("revocation only via challenge+consensus; no admin revoke method")

# 7. PARTIAL / REJECTED earn nothing and cannot be challenged/finalized
for verdict, reason in (("PARTIAL", "SOME_CLAIMS_UNSUPPORTED"),
                        ("REJECTED", "FABRICATED_REFERENCE")):
    c = setup(); register(c)
    H.call(c, H.C, c.commit_coi, 1, COI)
    H.call(c, H.C, c.submit_review, 1, R2_URL, H.bound_hash(H.WEB[R2_URL]), COI_TEXT)
    jury(verdict, reason)
    out = H.call(c, H.C, c.assess_review, 1)
    assert out.startswith(verdict), out
    H.set_time(H.now_unix() + 1000)
    H.expect_err(c, H.C, c.finalize_credit, 1, code="BAD_STATE")
    H.expect_err(c, H.B, c.challenge_review, 1, X_URL, H.bound_hash(H.WEB[X_URL]), "x", code="BAD_STATE")
    assert H.call(c, H.OUT, c.get_credits, H.C) == "0"
ok("PARTIAL/REJECTED: zero credit, no finalize, no challenge")

# 8. source swapped after commit fails closed at assessment (both bindings)
c = setup(); register(c)
H.call(c, H.B, c.commit_coi, 1, COI)
H.call(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT)
H.WEB[M_URL] = H.page("Manuscript silently replaced with different results.")
jury("GROUNDED", "ALL_CLAIMS_GROUNDED")
H.expect_err(c, H.B, c.assess_review, 1, code="EVIDENCE_MISMATCH")
c = setup(); register(c)
H.call(c, H.B, c.commit_coi, 1, COI)
H.call(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT)
H.WEB[R_URL] = H.page("Review silently replaced.")
H.expect_err(c, H.B, c.assess_review, 1, code="EVIDENCE_MISMATCH")
ok("manuscript/review source swap -> EVIDENCE_MISMATCH, state unchanged")

# 9. views + overview counters
c = setup(); register(c)
H.call(c, H.B, c.commit_coi, 1, COI)
H.call(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT)
jury("GROUNDED", "ALL_CLAIMS_GROUNDED"); H.call(c, H.B, c.assess_review, 1)
ov = json.loads(H.call(c, H.OUT, c.get_overview))
assert ov == {"challenge_window": "120", "coi_ttl": "600", "n_manuscripts": "1", "n_reviews": "1",
              "n_grounded": "1", "n_partial": "0", "n_rejected": "0",
              "n_challenged": "0", "n_revoked": "0", "n_credits": "0"}, ov
assert len(json.loads(H.call(c, H.OUT, c.list_manuscripts, 0, 50))) == 1
assert len(json.loads(H.call(c, H.OUT, c.list_reviews, 1))) == 1
H.expect_err(c, H.OUT, c.get_review, 99, code="REVIEW_NOT_FOUND")
ok("views and overview counters")


# 10. council: COI reveal/expiry, replay, redirect host, injection, mismatch
c = setup(); register(c)
H.call(c, H.B, c.commit_coi, 1, COI)
H.expect_err(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]),
             "a different disclosure", code="COI_MISMATCH")
H.set_time(H.now_unix() + 601)  # past coi_ttl=600
H.expect_err(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]),
             COI_TEXT, code="COI_EXPIRED")
H.call(c, H.B, c.commit_coi, 1, COI)  # expired commitment may be replaced
rid = H.call(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT)
r = json.loads(H.call(c, H.OUT, c.get_review, 1))
assert r["coi_text"] == COI_TEXT and r["coi_revealed_at"]
coi = json.loads(H.call(c, H.OUT, c.get_coi, 1, H.B))
assert coi["revealed"] == "1" and coi["coi_text"] == COI_TEXT
# replay: another wallet, identical review hash on same manuscript
H.call(c, H.C, c.commit_coi, 1, COI)
H.expect_err(c, H.C, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]),
             COI_TEXT, code="REPLAYED_REVIEW")
# injection_flag DETECTED forces REJECTED even if jury says GROUNDED
jury("GROUNDED", "ALL_CLAIMS_GROUNDED", flag="DETECTED")
out = H.call(c, H.B, c.assess_review, 1)
assert out.startswith("REJECTED") and "INJECTION_DETECTED" in out, out
r = json.loads(H.call(c, H.OUT, c.get_review, 1))
assert r["injection_flag"] == "DETECTED" and r["credit"] == "0"
assert r["evidence_refs"] == sorted(r["evidence_refs"]) and len(r["evidence_refs"]) == 4
# rubric / COI semantic mismatch reasons are valid REJECTED outcomes
for reason in ("RUBRIC_MISMATCH", "COI_MISMATCH"):
    c = setup(); register(c)
    H.call(c, H.B, c.commit_coi, 1, COI)
    H.call(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT)
    jury("REJECTED", reason)
    out = H.call(c, H.B, c.assess_review, 1)
    assert out.startswith("REJECTED") and reason in out, out
    assert json.loads(H.call(c, H.OUT, c.get_review, 1))["evidence_refs"] == \
        sorted(json.loads(H.call(c, H.OUT, c.get_review, 1))["evidence_refs"])
# malformed injection_flag fails closed
c = setup(); register(c)
H.call(c, H.B, c.commit_coi, 1, COI)
H.call(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT)
jury("GROUNDED", "ALL_CLAIMS_GROUNDED", flag="MAYBE")
H.expect_err(c, H.B, c.assess_review, 1, code="JURY_MALFORMED")
# redirect off the registered host fails closed even with matching body
c = setup()
H.WEB[M_URL] = (H.WEB[M_URL], "https://evil.example.net/manuscript-v1.html")
H.expect_err(c, H.A, c.register_manuscript, "T", M_URL, "v1",
             H.bound_hash(H.WEB[M_URL][0]), RUBRIC, "x", code="FETCH_FAILED")
# challenge injection cannot revoke: DETECTED forces UPHELD
c = setup(); register(c)
H.call(c, H.B, c.commit_coi, 1, COI)
H.call(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT)
jury("GROUNDED", "ALL_CLAIMS_GROUNDED"); H.call(c, H.B, c.assess_review, 1)
H.call(c, H.C, c.challenge_review, 1, X_URL, H.bound_hash(H.WEB[X_URL]), "ungrounded")
jury("REVOKED", "UNGROUNDED_PROVEN", flag="DETECTED")
out = H.call(c, H.C, c.resolve_challenge, 1)
assert out.startswith("UPHELD_CREDITED"), out
r = json.loads(H.call(c, H.OUT, c.get_review, 1))
assert r["challenge_injection_flag"] == "DETECTED"
assert r["challenge_evidence_refs"] == sorted(r["challenge_evidence_refs"])
assert len(r["challenge_evidence_refs"]) == 5
ok("council: COI commit-reveal+expiry, replay, redirect host, injection, mismatch")

# 11. no silent truncation + challenge recovery
BIG = "https://example.org/big.html"
c = setup(); H.WEB[BIG] = H.page("word " * 2000)  # extracted > 6000 chars
H.expect_err(c, H.A, c.register_manuscript, "Big", BIG, "v1",
             H.bound_hash(H.WEB[BIG]), RUBRIC, "x", code="TEXT_TOO_LONG")
assert json.loads(H.call(c, H.OUT, c.get_overview))["n_manuscripts"] == "0"
register(c); H.call(c, H.B, c.commit_coi, 1, COI)
H.expect_err(c, H.B, c.submit_review, 1, BIG, H.bound_hash(H.WEB[BIG]),
             COI_TEXT, code="TEXT_TOO_LONG")
H.call(c, H.B, c.submit_review, 1, R_URL, H.bound_hash(H.WEB[R_URL]), COI_TEXT)
jury("GROUNDED", "ALL_CLAIMS_GROUNDED")
out = H.call(c, H.OUT, c.assess_review, 1)  # outsider triggers recovery
assert out.startswith("GROUNDED"), out
H.expect_err(c, H.C, c.challenge_review, 1, BIG, H.bound_hash(H.WEB[BIG]),
             "big counter", code="TEXT_TOO_LONG")
H.call(c, H.C, c.challenge_review, 1, X_URL, H.bound_hash(H.WEB[X_URL]), "weak")
H.expect_err(c, H.OUT, c.expire_challenge, 1, code="CHALLENGE_ACTIVE")
del H.WEB[X_URL]  # counter-evidence source dies: resolve cannot proceed
H.expect_err(c, H.OUT, c.resolve_challenge, 1, code="FETCH_FAILED")
H.set_time(H.now_unix() + 121)  # one full window from filing (120s twin)
out = H.call(c, H.OUT, c.expire_challenge, 1)
assert out.startswith("CHALLENGE_LAPSED"), out
r = json.loads(H.call(c, H.OUT, c.get_review, 1))
assert r["status"] == "GROUNDED_PENDING_CHALLENGE"
assert r["challenge_verdict"] == "LAPSED:UNRESOLVED"
out = H.call(c, H.B, c.finalize_credit, 1)
assert out.startswith("CREDITED"), out
assert H.call(c, H.OUT, c.get_credits, H.B) == "1"
H.expect_err(c, H.OUT, c.expire_challenge, 1, code="BAD_STATE")
ok("TEXT_TOO_LONG fail-closed at bind; dead-evidence challenge lapses, credit recovers")

print(f"\n{len(PASS)}/11 offline groups passed")
