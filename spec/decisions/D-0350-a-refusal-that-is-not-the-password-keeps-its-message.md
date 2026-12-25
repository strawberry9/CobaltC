# D-0350 — A refusal that is not the password keeps the server's message

Status: decided by the implementer under the owner's approval of 2026-12-12 (fix after Update 222, a rapid push
without the release battery). Implemented by `CHG-0495`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0180, D-0348
Revisits: `[Pg-Auth]`'s mapping of an ErrorResponse during authentication
Affects: `spec/21`

## Problem

`[Pg-Auth]` made every ErrorResponse during the startup exchange whose SQLSTATE begins with `28` the error
`AuthFailed`, whose text is "authentication failed: the server refused the user name or the password", and
dropped the server's message. Class 28 holds two codes (PostgreSQL 19's `errcodes.txt`):

- `28P01` (invalid password): "password authentication failed for user …". The server reports it for an
  unknown user under SCRAM too, so as not to tell which users exist.
- `28000` (invalid authorization specification): everything else. `pg_hba.conf` rejects the connection ("…,
  no encryption" when the rule asks for TLS and the client has none) or has no entry for it; a role that may
  not log in; a role that does not exist under a method other than SCRAM; a client certificate required;
  channel binding failed; OAuth refused.

Found against a PostgreSQL 19 server set to accept only TLS (`hostnossl … reject`): a client that connected
with `sslmode=disable` was told its user name or password was wrong.

## Decision

Only `28P01` is `AuthFailed`. Any other ErrorResponse during the exchange, `28000` included, is `Server(e)`
with the server's severity, code and message ("FATAL: pg_hba.conf rejects connection for host "127.0.0.1",
user "cobaltc", database "cobaltc_test", no encryption (28000)").

## Consequences

A program that matched `AuthFailed` for a `pg_hba.conf` refusal or a role that may not log in now sees
`Server(e)` with code `28000`. `AuthFailed` keeps its meaning for a refused password and for a server that
fails to prove it knows the password (SCRAM's final message).

## What was measured

`conf.postgres-loopback` (both refusals and the wrong password against its mock server), GCC and Clang. The
client against a real PostgreSQL 19.0 that accepts TLS only (TLS 1.3, ML-KEM key exchange, an ML-DSA-87
certificate), GCC and Clang: without TLS, `Server` `28000` with "pg_hba.conf rejects connection … no
encryption"; a wrong password over TLS, `AuthFailed`.
