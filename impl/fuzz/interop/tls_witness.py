#!/usr/bin/env python3
"""Test build only (never part of std::tls): witnesses for the Z2 residue test.
Usage: tls_witness.py impl/std/tls.cb OUT
Adds `zw(label, secret)`, which appends the secret, every byte XORed with 0xa5 (so that the
witness is not itself a copy of the secret), as a hex line to the file named by the environment
variable TLS_ZW, and calls it where the handshake makes its secrets: the ephemeral private keys
(X25519/EC, the ML-KEM seed), the shared secret, the handshake and master secrets, the four
traffic secrets, and every record key and IV."""
import sys

src = open(sys.argv[1]).read()
if not src.startswith("import "):
    # impl/std/tls.cb itself (no imports: it is inside std): as a module of the test program it
    # imports std, and its own items shadow std::tls's inside it.
    src = "import std;\n" + src


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, "expected %d of %r, found %d" % (count, old[:60], src.count(old))
    src = src.replace(old, new)


rep('''fn keys_from(slice<u8, shared> secret, u16 suite) : RecordKeys
{
    Vec<u8> none = Vec::new();
    HashKind kind = suite_hash(suite);
    RecordKeys {
        .key = hkdf_expand_label_with(kind, secret, "key", &none, suite_key_len(suite)),
        .iv = hkdf_expand_label_with(kind, secret, "iv", &none, 12),
        .seq = 0,
        .secret = Vec::from_slice(secret),
        .suite = suite,
    }
}
''', '''fn zw(StringView label, slice<u8, shared> secret)
{
    String path = match (env_var("TLS_ZW"))
    {
        Ok(Some(p)) : p,
        _           : return,
    };
    String line = String::copy(label);
    for (usize i = 0; i < slice_len(secret); i += 1)
    {
        String::append(&mut line, &sprintf(" %02x", secret[i] ^ 0xa5));
    }
    String::append(&mut line, "\\n");
    if (Ok(f) = File::append(&path))
    {
        _ = File::write_text(&mut f, &line);
    }
}

fn keys_from(slice<u8, shared> secret, u16 suite) : RecordKeys
{
    Vec<u8> none = Vec::new();
    HashKind kind = suite_hash(suite);
    RecordKeys made = RecordKeys {
        .key = hkdf_expand_label_with(kind, secret, "key", &none, suite_key_len(suite)),
        .iv = hkdf_expand_label_with(kind, secret, "iv", &none, 12),
        .seq = 0,
        .secret = Vec::from_slice(secret),
        .suite = suite,
    };
    zw("record-key", &made.key);
    zw("record-iv", &made.iv);
    made
}
''')
rep('''        SecretBytes k = x25519_private_key();
''', '''        SecretBytes k = x25519_private_key();
        zw("ephemeral-x25519", SecretBytes::as_slice(&k));
''')
rep('''        SecretBytes k = ec_private_key(curve);
''', '''        SecretBytes k = ec_private_key(curve);
        zw("ephemeral-ec", SecretBytes::as_slice(&k));
''')
rep('''        MlKemKey k = MlKemKey::generate(kem_params(group_kem(g)));
''', '''        MlKemKey k = MlKemKey::generate(kem_params(group_kem(g)));
        SecretBytes seed = MlKemKey::seed(&k);
        zw("ephemeral-mlkem-seed-d", &SecretBytes::as_slice(&seed)[0..32]);
        zw("ephemeral-mlkem-seed-z", &SecretBytes::as_slice(&seed)[32..64]);
''')
for name in ("c_hs", "s_hs", "c_ap", "s_ap"):
    old = "    SecretBytes %s = kept(derive_secret(" % name
    assert src.count(old) == 2, name
    out = []
    for line in src.split("\n"):
        out.append(line)
        if line.startswith(old):
            out.append('    zw("traffic-%s", SecretBytes::as_slice(&%s));' % (name, name))
    src = "\n".join(out)
for name in ("handshake_secret", "master"):
    old = "    SecretBytes %s = kept(hkdf_extract_with(" % name
    assert src.count(old) == 2, name
    out = []
    for line in src.split("\n"):
        out.append(line)
        if line.startswith(old):
            out.append('    zw("%s", SecretBytes::as_slice(&%s));' % (name, name))
    src = "\n".join(out)
rep('''    SecretBytes handshake_secret = kept(hkdf_extract_with(kind, &derived, SecretBytes::as_slice(&shared)));
''', '''    zw("shared", SecretBytes::as_slice(&shared));
    SecretBytes handshake_secret = kept(hkdf_extract_with(kind, &derived, SecretBytes::as_slice(&shared)));
''')
rep('''    SecretBytes handshake_secret = kept(hkdf_extract_with(kind, &derived, SecretBytes::as_slice(&exchange.secret)));
''', '''    zw("shared", SecretBytes::as_slice(&exchange.secret));
    SecretBytes handshake_secret = kept(hkdf_extract_with(kind, &derived, SecretBytes::as_slice(&exchange.secret)));
''')
open(sys.argv[2], "w").write(src)
print("witnesses: %d lines" % src.count("\n"))
