#!/usr/bin/env python3
"""The fuzz probes of std::tls, appended to a copy of tls.cb.
Usage: tls_probe.py IN OUT      (IN: impl/std/tls.cb)
Nothing existing changes: a section of exported functions is added at the end, each a thin
call into one private parser, so that a fuzz program (tlsfuzz.cb, written as the rounds of
impl/fuzz/fuzz.cb are) can feed it bytes. The probes are for the fuzz build only."""
import sys

src = open(sys.argv[1]).read()
assert "---- fuzz probes" not in src
if not src.startswith("import "):
    # impl/std/tls.cb itself (no imports: it is inside std): as a module of the fuzz program it
    # imports std, and its own items shadow std::tls's inside it. The x509 values it takes and
    # gives are then std's own, the fuzz program's.
    src = "import std;\n" + src
src += '''
// ---- fuzz probes (the fuzz build only; not part of std::tls) -----------

const array<u16, 8> PROBE_GROUPS = [0x001d, 0x0017, 0x0018, 0x11ec, 0x11eb, 0x11ed, 0x0201, 0x0202];

/// How many key-exchange groups the share probes know (index 0 to this minus one).
export fn probe_group_count() : usize
{
    8
}

/// A client's key share for group `index`, kept to finish an exchange with.
export resource struct ProbeShare
{
    KeyShare share;
}

export fn ProbeShare::drop(ref<ProbeShare, exclusive> self)
{
}

export fn ProbeShare::new(usize index) : ProbeShare
{
    ProbeShare { .share = KeyShare::generate(PROBE_GROUPS[index]) }
}

/// The bytes the client sends: the base of the server's share parser.
export fn ProbeShare::public(ref<ProbeShare, shared> p) : Vec<u8>
{
    Vec::clone(&p.share.public)
}

/// T3, the client's side: the server's share `reply` finished against the kept key. 0 for a secret,
/// 1 for a refusal.
export fn ProbeShare::finish(ref<ProbeShare, shared> p, slice<u8, shared> reply) : u8
{
    match (KeyShare::finish(&p.share, reply))
    {
        Ok(_)  : 0,
        Err(_) : 1,
    }
}

/// T3, the server's side: the client's share `share` for group `index`. The server's reply for an
/// accepted share (the base of the client's parser), None for a refusal.
export fn probe_server_share(usize index, slice<u8, shared> share) : Option<Vec<u8>>
{
    match (server_exchange(PROBE_GROUPS[index], share))
    {
        Ok(e)  :
        {
            Exchange { share: reply, secret: _ } = e;
            Some(reply)
        },
        Err(_) : None,
    }
}

// A message as the handshake reader hands one on: at least its four-byte
// header, whose length is that of the rest (`next_message` gives nothing
// else, so the parsers behind it rely on it). None for fewer than 4 bytes.
fn probe_framed(slice<u8, shared> m) : Option<Vec<u8>>
{
    if (slice_len(m) < 4 || slice_len(m) - 4 > 0xff_ffff)
    {
        return None;
    }
    Vec<u8> out = Vec::from_slice(m);
    usize n = slice_len(m) - 4;
    out[1] = narrow<u8>(n >> 16);
    out[2] = narrow_wrapping<u8>(n >> 8);
    out[3] = narrow_wrapping<u8>(n);
    Some(out)
}

/// a Certificate message for `chain` with `staple` on the leaf (empty for none): the base.
export fn probe_certificate_message(slice<u8, shared> context, slice<Certificate, shared> chain, slice<u8, shared> staple) : Vec<u8>
{
    certificate_message(context, chain, staple)
}

/// the Certificate message `m` read as either side reads its peer's (`status_asked`: a client
/// that sent status_request). 0 when it parses, 1 when it is refused.
export fn probe_certificate(slice<u8, shared> m, bool status_asked) : u8
{
    Vec<u8> framed = match (probe_framed(m))
    {
        Some(f) : f,
        None    : return 1,
    };
    match (certificate_list(&framed, status_asked))
    {
        Ok(_)  : 0,
        Err(_) : 1,
    }
}

/// the Certificate message `m` read by a client that asked for status, and the staple it carries
/// judged for `leaf` under a policy that requires status. 0 when the status is established, 1 otherwise.
export fn probe_staple_message(slice<u8, shared> m, ref<Certificate, shared> leaf, ref<Certificate, shared> issuer, ref<DateTime, shared> now) : u8
{
    Vec<u8> framed = match (probe_framed(m))
    {
        Some(f) : f,
        None    : return 1,
    };
    PeerChain chain = match (certificate_list(&framed, true))
    {
        Ok(c)  : c,
        Err(_) : return 1,
    };
    probe_staple(&chain.staple, leaf, issuer, now)
}

/// the staple `staple` alone judged for `leaf`, issued by `issuer`, as x509 judges it inside the
/// chain verification (`OcspResponse::parse`, `OcspResponse::status`).
export fn probe_staple(slice<u8, shared> staple, ref<Certificate, shared> leaf, ref<Certificate, shared> issuer, ref<DateTime, shared> now) : u8
{
    CertPolicy policy = CertPolicy::standard();
    policy.require_status = true;
    OcspResponse response = match (OcspResponse::parse(staple))
    {
        Ok(r)  : r,
        Err(_) : return 1,
    };
    match (OcspResponse::status(&response, leaf, issuer, &policy, now))
    {
        StatusGood : 0,
        _          : 1,
    }
}

/// the CertificateRequest `m` read as the client reads it. 0 when it parses, 1 when refused.
export fn probe_certificate_request(slice<u8, shared> m) : u8
{
    Vec<u8> framed = match (probe_framed(m))
    {
        Some(f) : f,
        None    : return 1,
    };
    match (certificate_request_parse(&framed))
    {
        Ok(_)  : 0,
        Err(_) : 1,
    }
}
'''
open(sys.argv[2], "w").write(src)
print("probes added: %d lines" % src.count("\n"))
