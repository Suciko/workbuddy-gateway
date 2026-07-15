# CodeBuddy authentication routing and account retirement design

## Goal

Stop the proxy from using a credential different from the channel selected by
NewAPI, isolate only confirmed invalid credentials across a proxy restart, and
retire virtual accounts 11 and 12 without losing their data.

## Scope

- NewAPI remains the authoritative channel selector.
- A proxy lease may record a request's selected key, but must never replace the
  incoming key with a previously leased key.
- Only a confirmed authentication failure is quarantined. A bare HTTP 401 or
  403 is insufficient; the upstream body must indicate an inactive, expired,
  revoked, or invalid credential.
- Confirmed authentication failures remove leases for that key, quarantine it
  for 24 hours, and are returned to NewAPI. The proxy does not silently retry
  another NewAPI-managed channel.
- Quarantine state survives `local_proxy` restarts.
- Accounts 11 and 12 are disabled and removed from active storage on both
  local and cloud hosts, then archived under a dated `legacy/` directory.

## Routing and error handling

1. NewAPI selects a channel and sends its key to `local_proxy`.
2. `local_proxy` uses exactly that key for the upstream request. If a lease for
   the user exists with another key, the proxy revokes or updates that lease;
   it does not modify the incoming key.
3. On an explicit quota-exhaustion response, existing quota behavior remains:
   remove leases for the exhausted key and apply the short quarantine.
4. On a confirmed authentication failure, remove all leases for the key and
   write a 24-hour quarantine record. Do not retry with a different
   NewAPI-managed channel. NewAPI receives the error against the same channel
   that actually made the request and can apply its own channel policy.
5. On a non-auth 401/403, preserve the key and lease and return the response.

## Persistent quarantine state

Use a small proxy-owned JSON state file in the mounted `logs/` directory. It
contains SHA-256 key fingerprints, expiry timestamps, and the reason; never
raw credentials. The state helper loads it at startup, removes expired records
on read/write, and writes atomically. Runtime callers use helper methods rather
than directly reading the in-memory map.

## Account 11 and 12 retirement

For each of `Tencent-CodeBuddy-11-Virtual` and
`Tencent-CodeBuddy-12-Virtual`:

1. In the relevant `one-api.db`, set the channel inactive and remove its
   `abilities` rows.
2. Verify NewAPI has no enabled ability for the channel.
3. Move, rather than delete, its credential JSON and account directory into a
   dated `legacy/retired-2026-07-15/` directory on both local and cloud hosts.
4. Restart services only after the database and files are consistent.
5. Verify the credits/check-in views no longer list either account and the
   archived data is present.

Account 9 is outside this request but must remain disabled wherever the
retirement action is performed; it must not be re-enabled by the priority
refresh job.

## Tests and acceptance criteria

- Unit tests distinguish confirmed `inactive` authentication failures from
  generic 401/403 responses.
- A confirmed auth failure removes the affected leases and creates a
  24-hour persisted quarantine; after reloading state, the key remains
  unavailable.
- A generic 401/403 does not alter leases or quarantine state.
- A lease for a different key cannot override the key NewAPI supplied.
- Existing explicit quota-exhaustion behavior and ordinary 429 behavior remain
  covered.
- Local and cloud verification show 11/12 disabled, without abilities, absent
  from active credential/account directories, and present in dated archives.
