# CHG-0495 — A refusal that is not the password keeps the server's message

Status: implemented (edition 2026.121202); Update 223
Affects: `spec/21` 4.99.0, `spec/conformance.md` 3.338.0; `impl/std/database/postgres.cb`, generated from it
(`impl/front/prelude.cb`); `impl/conformance/21-standard-library-semantics/postgres_loopback_ok.cb`,
`http_connect_with_crls_ok.cb`; D-0350.

## Why

D-0350: every SQLSTATE of class 28 during authentication was `AuthFailed` ("the server refused the user name or
the password"), the server's message dropped, so a connection `pg_hba.conf` refused for having no TLS read as a
wrong password.

## What changes

| Item | Was | Now |
|---|---|---|
| ErrorResponse `28P01` during authentication | `AuthFailed` | `AuthFailed` |
| ErrorResponse `28000` (pg_hba.conf, a role that may not log in, …) | `AuthFailed` | `Server(e)`, the server's message |

`conf.postgres-loopback` gains two refusals of its mock server (`pg_hba.conf` before authentication, a role that
may not log in after it).

Also: `conf.http-connect-with-crls` failed on Update 222's remote Windows run. The client refused the revoked leaf
as on Linux, but its server saw a reset instead of alert 44: the client sends the alert and closes with the rest of
the server's flight unread, and Windows answers that close with a reset that can discard the alert before the
server reads it. The case's server now counts either as the refusal; the alert itself stays checked at the server
by `conf.tls-mldsa-status`. `std` unchanged.

## Migration

A program that matched `AuthFailed` for these refusals matches `Server(e)` with `e.code == "28000"`.
