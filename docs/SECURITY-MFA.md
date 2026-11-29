# Sign-in and two-factor authentication (authenticator app)

Folionyx can run with local accounts and two-factor sign-in using an authenticator app (TOTP, RFC 6238). It uses
the Python standard library only. Turning it on means HMRC gets a real `Gov-Client-Multi-Factor` fraud-prevention
header, which clears the "missing / empty Gov-Client-Multi-Factor" advisory.

## How it works

| Part | What it does |
|---|---|
| Accounts | Optional. **Until the first account is created, Folionyx works as before**: one local user, no sign-in, and an empty Multi-Factor header. Once an account exists, every API call needs a signed-in session. Static files and `/api/info` stay open. |
| Passwords | At least 12 characters. Stored as PBKDF2-HMAC-SHA256 (600,000 iterations, per-user salt). |
| Authenticator app | SHA-1, 6 digits, 30-second steps, 160-bit random secret: the profile every authenticator app supports. Set-up shows a QR code (pure-Python encoder, SVG), the manual key and the `otpauth://` link. It is only switched on after a valid code is entered (within 15 minutes). |
| Drift and reuse | Accepts the previous, current and next 30-second code. A code, or any older code, can never be used twice: the last used step is stored. |
| Rate limit | 5 failed passwords or codes in 15 minutes locks that account for 15 minutes. This applies even if the right code is entered during the lock. |
| Recovery codes | 10 one-time codes (`abcde-fghjk`), shown once and downloadable as .txt. Stored only as salted PBKDF2 hashes. Signing in with one counts as factor type `OTHER`. New codes can be made with a current authenticator code. |
| Sessions | Random 256-bit token in an `HttpOnly; SameSite=Strict` cookie, held in memory only. Ends after 60 minutes idle or 12 hours. Every POST also needs the `X-Folionyx` header and a same-origin request. |
| Secrets at rest | TOTP secrets are sealed (HMAC-SHA256 CTR stream + encrypt-then-MAC, random nonce) with a 256-bit key. The key comes from `FOLIONYX_AUTH_KEY` (64 hex characters) or from `app/data/private/auth.key` (mode 0600, created on first use). Python's standard library has no AES, so this protects the users file and its backups, but not someone who can read both the users file and the key file. For that, keep the key in `FOLIONYX_AUTH_KEY` from the OS keychain or a password manager. |
| Logs | `app/data/private/auth-audit.jsonl` records events, usernames and times only: never passwords, secrets, codes or tokens. |
| Never shipped | `app/data/private/` is never served by `/api/file`, never synced to the store and never zipped. |

## Roles and the MFA policy

Roles: `admin`, `preparer`, `approver`, `submitter`. The first account gets all four.

* **Approving** (`/approvals/decide`) needs the `approver` role.
* **Submitting** (any `…/submit` route: HMRC VAT, ITSA, RTI, CT600, CIS, P11D, Companies House) needs the `submitter` role.
* Policy **"Require two-factor sign-in for anyone who can approve or submit HMRC / Companies House filings"** is **on by default**:
  * a person with either role must have enrolled an authenticator, and signed in with it in that session, before Folionyx accepts an approval or a submission;
  * they cannot turn off two-factor sign-in while they hold those roles;
  * admin changes also need a two-factor session.
* When a decision is recorded by a signed-in user, the audit log and `approval-log.csv` note "recorded by NAME (signed in as USER, two-factor TOTP)". The approver can still be someone else, for example the client approving by email.

## HMRC header

`Gov-Client-Multi-Factor: type=TOTP&timestamp=2026-11-29T15%3A18%3A18.484Z&unique-reference=<64 hex>`

* `timestamp` is the UTC time of the last successful prompt, sent as `yyyy-MM-ddThh:mm:ss.sssZ` and percent-encoded.
* `unique-reference` is the SHA-256 of an install salt plus a random factor ID. It is the same on every call for one authenticator, changes if the user re-enrols, and is never derived from the secret.
* A recovery-code sign-in is sent as `type=OTHER` with its own reference.
* The values come only from the server-side session. Anything the browser sends about MFA, or an `_auth` field, is discarded.
* `Gov-Client-User-IDs` includes `folionyx=<username>` when someone is signed in.

**HMRC sandbox check (29 Nov 2026):** Test Fraud Prevention Headers `validate` with a real TOTP sign-in returned **VALID_HEADERS** (spec 3.3, no errors, no warnings).

## Set-up steps (UI)

1. Open **Account & security** (sidebar, or the link at the bottom of the sidebar).
2. **Turn on sign-in:** enter a username, your full name and a password (12+ characters). This account is the admin.
3. Click **Set up authenticator app**:
   * scan the QR code with your authenticator app; if you can't scan, enter the setup key shown (time-based, 6 digits);
   * type the current 6-digit code and click **Turn on two-factor sign-in**.
4. **Save the 10 recovery codes** (download the .txt or store them in a password manager), then click **I have saved them**.
5. From then on, signing in asks for your password and then the 6-digit code. *Lost your phone?* Use a recovery code.
6. Admins can add users and set their roles, reset someone's two-factor, and change the policy on the same page.

Restart the Folionyx server after updating to this version.
