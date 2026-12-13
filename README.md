# PeerProof

An open peer-review **grounding** ledger on GenLayer. PeerProof does not score
review quality. Validators verify one checkable thing: is every material claim
a review makes about a manuscript actually grounded in the registered
manuscript text, under the rubric committed at registration?

Verdicts: `GROUNDED` / `PARTIAL` / `REJECTED`, each with a fixed reason code.

## How it works

1. **Register a manuscript** — public URL + version + SHA-256 of its extracted
   text. The contract fetches the page and fails closed (`EVIDENCE_MISMATCH`)
   if the hash does not match. The grounding rubric text and its hash are
   stored immutably; there is no update method. Register the final URL: when
   the fetch response exposes a redirect target, a redirect off the
   registered host fails closed even if the body hash matches.
2. **Commit a conflict-of-interest disclosure hash** — mandatory before a
   review can be submitted. Authors cannot review their own manuscript. One
   review per wallet per manuscript, and an identical review hash cannot be
   replayed by another wallet on the same manuscript. An unrevealed
   commitment expires after the COI TTL and may then be re-committed; a live
   commitment is immutable.
3. **Submit a review and reveal the disclosure** — URL + SHA-256, fetched and
   hash-verified the same way, plus the disclosure text, which must hash to
   the earlier commitment (`COI_MISMATCH` otherwise, with no state change).
   The revealed disclosure is public on the review record.
4. **Assess grounding** — author or reviewer triggers a validator jury that
   re-fetches both bound sources and checks the review's claims against the
   manuscript under the rubric. The `strict_eq` object is the full normalized
   `{verdict, reason_code, injection_flag, evidence_refs}`, where
   `evidence_refs` is the sorted set of bound evidence hashes (manuscript,
   rubric, review, COI — plus counter-evidence in a challenge), computed by
   the contract from its own facts rather than chosen by the jury, so
   validators can settle on it. Content, rubric or COI mismatch forces
   `REJECTED` (`RUBRIC_MISMATCH` / `COI_MISMATCH`), never `PARTIAL`, and a
   detected injection attempt in the review text forces
   `REJECTED` / `INJECTION_DETECTED`.
5. **Challenge window** — a `GROUNDED` review earns nothing yet. Anyone except
   the reviewer may file a public, hash-bound counter-evidence challenge.
   Resolution is by validator consensus: `UPHELD` (credit mints) or `REVOKED`
   (no credit). An injection attempt in the counter-evidence cannot revoke.
   Revocation exists only on this path — there is no author or admin revoke.
6. **Credit** — non-transferable ledger entry, minted only for a `GROUNDED`
   review that passes its challenge window unflagged, or whose challenge is
   resolved `UPHELD`. `PARTIAL` and `REJECTED` reviews earn zero.

No funds are held and there is no payout surface.

## Deployments (GenLayer Studio, chain 61999)

- Production (14-day challenge window, 30-day COI TTL): `0x4BF1de54a250DC9ddc5f5558D38bE3651EC357C3`
- Twin (120-second challenge window, 600-second COI TTL, proof deployment): `0xb915B8584Aef75038a2938BC7f38bF31BF9CC124`
- dApp: https://peerproof-cyan.vercel.app

Constructor: `PeerProof(challenge_window_seconds, coi_ttl_seconds)` —
production `(1209600, 2592000)`, twin `(120, 600)`.

## Tests

Offline negative + lifecycle suite (11 groups: hash binding, COI
commit-reveal and expiry, self-review, duplicate and replayed review, jury
malformed, injection flag, rubric/COI mismatch, redirect final-host,
challenge freeze, upheld/revoked paths, partial/rejected zero credit,
source-swap fail-closed, text-length fail-closed, challenge lapse recovery):

```bash
python3 tests/test_offline.py
```

## Known limits (steward pre-answers)

**Sybil.** The one-review and self-review gates are per wallet, not per
human. PeerProof makes no identity claim: one person with several wallets
could review the same manuscript several times, or review their own
manuscript from a second wallet. What bounds the damage is that credits are
non-transferable ledger entries with no monetary value and no payout
surface, every review and revealed COI disclosure is public, identical
review text cannot be replayed across wallets, and any grounded review can
be publicly challenged and revoked by consensus. Treat a credit as evidence
that a grounded review survived public challenge, not as proof of a unique
human reviewer.

**Text length.** Bound manuscript, review and counter-evidence texts are
capped at 6,000 extracted characters. Anything longer is refused at
binding with `TEXT_TOO_LONG` and no state change — the jury never judges a
silently truncated text. Anyone may trigger assessment or challenge
resolution, and a challenge left unresolved for one full challenge window
can be lapsed by anyone (`expire_challenge`), so a dead counter-evidence
source cannot lock a credit forever.

**Source death.** Manuscript, review and counter-evidence texts live at
public URLs bound by SHA-256. If a source dies or changes, assessment and
challenge resolution fail closed (`FETCH_FAILED` / `EVIDENCE_MISMATCH`) with
no state change and no credit minted or revoked on missing evidence; the
call can be retried if the same content returns at the same URL. A review
already assessed `GROUNDED` can still finalize after its unflagged challenge
window, because that decision was made while the evidence was live. Keeping
the manuscript reachable is the author's responsibility; the contract never
settles on evidence it could not fetch and hash-verify.

## dApp

Manuscript-desk UI in `dapp/` (React + Vite + genlayer-js): live chain numbers,
manuscript/review matrix, and real controls for register, COI commit, review
with COI reveal, assess, challenge, resolve and finalize.

```bash
cd dapp && npm install && npm run build
```
