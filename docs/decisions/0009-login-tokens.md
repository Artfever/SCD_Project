# 0009. Signed tokens at the gateway, scrypt passwords in M2

- **Status:** Proposed
- **Context:** The gateway has to know who is calling, may run as several replicas, and should not
  add a heavy dependency.
- **Options:** (1) Server sessions in Redis, (2) a JWT library, (3) a small HMAC-signed token made
  with the standard library.
- **Decision:** Option 3 with a 24 hour life, one secret shared by all replicas. Passwords are
  hashed with scrypt in M2, which alone sees the hashes.
- **Why:** About 60 lines, fully tested, nothing to store and no algorithm negotiation to attack.
- **Cost:** A token cannot be revoked before it expires, short of changing the secret.
- **AI use:** Drafted by Claude Code. Options and numbers still to be checked by both members.
