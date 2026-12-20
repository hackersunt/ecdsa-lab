#!/usr/bin/env python3
"""
btc_lab.py — laborator local: există backdoor în curbele NIST?

Module:
  0 hash        hash vs criptare (avalanche)
  1 dualec      backdoor real Dual_EC_DRBG, atac executat
  2 invar       invarianța la alegerea generatorului (secp256k1)
  3 audit       audit de parametri + control pozitiv pe curbe-jucărie
  4 seed        proveniență seed P-521 (lrand48 + FIPS 186-4, 6 variante)
  5 nonce       atac real: reutilizarea nonce-ului k în ECDSA (secp256k1)
  v             verdict
  all           tot, în ordine

Fără dependențe. Python 3.8+ (necesită pow(x,-1,m)).
"""

import hashlib, secrets, sys, os, time, math

if os.name == "nt":
    os.system("")                      # activează VT / ANSI în cmd

C = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
def col(s, n): return f"\033[{n}m{s}\033[0m" if C else s
R = lambda s: col(s, "31"); G = lambda s: col(s, "32")
Y = lambda s: col(s, "33"); B = lambda s: col(s, "34")
D = lambda s: col(s, "90"); BOLD = lambda s: col(s, "1")

# ---------------------------------------------------------------- curbe
class Curve:
    def __init__(s, name, p, a, b, n, Gx, Gy):
        s.name, s.p, s.a, s.b, s.n, s.G = name, p, a, b, n, (Gx, Gy)

N521 = int("01" + "F" * 65 +
           "A51868783BF2F966B7FCC0148F709A5D03BB5C9B8899C47AEBB6FB71E91386409", 16)

SECP256K1 = Curve("secp256k1", 2**256 - 2**32 - 977, 0, 7,
    0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141,
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)

P256 = Curve("P-256", 2**256 - 2**224 + 2**192 + 2**96 - 1,
    2**256 - 2**224 + 2**192 + 2**96 - 4,
    0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B,
    0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551,
    0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
    0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)

P521 = Curve("P-521", 2**521 - 1, 2**521 - 4,
    0x0051953EB9618E1C9A1F929A21A0B68540EEA2DA725B99B315F3B8B489918EF109E156193951EC7E937B1652C0BD3BB1BF073573DF883D2C34F1EF451FD46B503F00,
    N521,
    0x00C6858E06B70404E9CD9E3ECB662395B4429C648139053FB521F828AF606B4D3DBAA14B5E77EFE75928FE1DC127A2FFA8DE3348B3C1856A429BF97E7E31C2E5BD66,
    0x011839296A789A3BC0045C8A5FB42C7D1BD998F54449579B446817AFBD17273E662C97EE72995EF42640C550B9013FAD0761353C7086A272C24088BE94769FD16650)

def inv(a, m): return pow(a % m, -1, m)

def add(P, Q, c):
    if P is None: return Q
    if Q is None: return P
    p = c.p
    if P[0] == Q[0]:
        if (P[1] + Q[1]) % p == 0: return None
        l = (3 * P[0] * P[0] + c.a) * inv(2 * P[1], p) % p
        x = (l * l - 2 * P[0]) % p
        return (x, (l * (P[0] - x) - P[1]) % p)
    l = (Q[1] - P[1]) * inv((Q[0] - P[0]) % p, p) % p
    x = (l * l - P[0] - Q[0]) % p
    return (x, (l * (P[0] - x) - P[1]) % p)

def mul(k, P, c):
    Rr, Bb, k = None, P, k % c.n
    while k:
        if k & 1: Rr = add(Rr, Bb, c)
        Bb = add(Bb, Bb, c); k >>= 1
    return Rr

def decompress(x, c):
    assert c.p % 4 == 3, "sqrt rapid cere p ≡ 3 (mod 4)"
    y2 = (x * x * x + c.a * x + c.b) % c.p
    y = pow(y2, (c.p + 1) // 4, c.p)
    if y * y % c.p != y2: return []
    return [(x, y), (x, (c.p - y) % c.p)]

def rnd(c): return secrets.randbelow(c.n - 1) + 1
def hx(v, n=20):
    s = format(v, 'x')
    return s if len(s) <= n else s[:n] + "…" + s[-4:]

def selftest():
    for c in (SECP256K1, P256, P521):
        assert c.n.bit_length() == c.p.bit_length(), f"ordin cu lungime greșită pe {c.name}"
        assert mul(c.n, c.G, c) is None, f"ordin greșit pentru {c.name}"
        assert abs(c.p + 1 - c.n) <= 2 * math.isqrt(c.p) + 2, f"Hasse pică pe {c.name}"
        assert c.n < c.p, f"n ≥ p pe {c.name}"
    print(G("  selftest ok: lungime, n·G = O și Hasse valide pe toate trei"))
    print(D("  (n·G = O singur nu ajunge: și un multiplu al ordinii dă O. Hasse departajează.)"))

# ---------------------------------------------------------------- 0
def m_hash():
    print(BOLD("\n[0] Hash nu e criptare"))
    t = "satoshi"
    alt = t[:-1] + chr(ord(t[-1]) ^ 1)
    a = hashlib.sha256(t.encode()).digest()
    b = hashlib.sha256(alt.encode()).digest()
    bits = sum(bin(x ^ y).count("1") for x, y in zip(a, b))
    print(f"  input     {t}")
    print(f"  sha256    {a.hex()}")
    print(f"  modificat {alt}")
    print(f"  sha256    {b.hex()}")
    print(f"  biți schimbați: {Y(str(bits))}/256 — jumătate din digest, dintr-un caracter.")
    print(D("  Unidirecțional, fără cheie. Nu „decriptezi“ nimic."))

# ---------------------------------------------------------------- 1
def m_dualec():
    """r = x(s·P); s ← x(s·Q). Atacatorul are e cu Q = e·P."""
    print(BOLD("\n[1] Backdoor real: Dual_EC_DRBG"))
    c = P256
    P = c.G                      # P-ul real din SP 800-90A
    e = rnd(c)
    Q = mul(e, P, c)
    s = rnd(c)
    outs = []
    for _ in range(6):
        r = mul(s, P, c)
        outs.append(r[0])
        s = mul(s, Q, c)[0]              # starea se înmulțește cu Q
    print("  Q = e·P   (Q public; e secret, doar la atacator)")
    print(f"  e = {hx(e, 24)}")
    print("  outputuri emise:")
    for i, v in enumerate(outs): print(f"    #{i+1}  {hx(v)}")

    cands = [T for T in (mul(e, T, c) for T in decompress(outs[0], c)) if T]
    hit = None
    for T in cands:
        st, row = T[0], []               # T[0] = x(s·Q) = starea următoare
        for _ in range(5):
            r = mul(st, P, c); row.append(r[0])
            st = mul(st, Q, c)[0]
        if row == outs[1:]: hit = row; break
    print(Y("\n  atacatorul are doar outputul #1. Îl înmulțește cu e:"))
    for i, v in enumerate(outs[1:]):
        ok = bool(hit) and hit[i] == v
        print(f"    #{i+2}  {G('✓') if ok else R('✗')}  {hx(v)}")
    if hit:
        print(G("  REZULTAT: 5/5 prezise. Determinism, exploatat prin cei doi generatori."))
    else:
        print(R("  eșec — reîncearcă"))

# ---------------------------------------------------------------- 2
def m_invar():
    print(BOLD("\n[2] Invarianța la generator (secp256k1)"))
    c = SECP256K1
    d = rnd(c); Gp = mul(d, c.G, c)
    print(f"  G  = {hx(c.G[0], 26)}")
    print(f"  G' = {hx(Gp[0], 26)}   (G' = d·G)")
    for _ in range(3):
        k = rnd(c)
        a = mul(k, c.G, c); b = mul(k, Gp, c)
        print(f"\n  k = {hx(k, 14)}")
        print(f"    pe G : {hx(a[0], 22)}")
        print(f"    pe G': {hx(b[0], 22)}")
        print(f"    b == d·a ? {G('da') if mul(d, a, c)[0] == b[0] else R('nu')}")
    print(D("\n  Relație fixă, publică, bijectivă. Un generator „viclean“ n-are unde ascunde un e."))

# ---------------------------------------------------------------- 3
def legendre(a, p):
    r = pow(a % p, (p - 1) // 2, p)
    return 1 if r == 1 else (0 if r == 0 else -1)

def count_pts(a, b, p):
    n = 1
    for x in range(p):
        r = (x * x * x + a * x + b) % p
        if r == 0: n += 1
        elif legendre(r, p) == 1: n += 2
    return n

def is_prime(n):
    if n < 2: return False
    for q in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % q == 0: return n == q
    d, s = n - 1, 0
    while d % 2 == 0: d //= 2; s += 1
    for a in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        x = pow(a, d, n)
        if x in (1, n - 1): continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1: break
        else: return False
    return True

def emb_deg(p, n, cap=200):
    t = 1
    for k in range(1, cap + 1):
        t = t * p % n
        if t == 1: return k
    return None

def audit(name, c, n, note=""):
    disc = (4 * c.a**3 + 27 * c.b**2) % c.p
    t = c.p + 1 - n
    k = emb_deg(c.p, n) if n > 1 else None
    dbits = abs(4 * c.p - t * t).bit_length()
    checks = [
        ("singulară", disc == 0),
        ("anomală (n=p)", n == c.p),
        ("Hasse încălcat", abs(t) > 2 * math.isqrt(c.p) + 1),
        ("embedding degree ≤ 20", k is not None and k <= 20),
        ("|D| CM < 40 biți", dbits < 40),
        ("n nu e prim", not is_prime(n)),
    ]
    bad = [nm for nm, v in checks if v]
    tag = R("SLAB: " + ", ".join(bad)) if bad else G("curat")
    print(f"\n  {name}  →  {tag}")
    print("    " + "  ".join((R("✗") if v else G("✓")) + " " + nm for nm, v in checks))
    print(D(f"    |D| ≈ {dbits} biți, k = {k if k else '>200'}" + (f"   {note}" if note else "")))

def m_audit():
    print(BOLD("\n[3] Audit de parametri, cu control pozitiv"))
    print(D("  Caut curbe-jucărie pe p=101 care chiar sunt slabe."))
    p, toy = 101, {}
    for a in range(1, p):
        for b in range(1, p):
            if (4 * a**3 + 27 * b**2) % p == 0: continue
            n = count_pts(a, b, p)
            if n == p and "anom" not in toy: toy["anom"] = (a, b, n)
            if "emb" not in toy:
                k = emb_deg(p, n, 12)
                if k: toy["emb"] = (a, b, n, k)
            if len(toy) == 2: break
        if len(toy) == 2: break

    audit("secp256k1", SECP256K1, SECP256K1.n, "ordin publicat, h=1")
    audit("P-521", P521, P521.n, "ordin publicat, h=1")
    if "anom" in toy:
        a, b, n = toy["anom"]
        audit(f"jucărie anomală (a={a}, b={b})", Curve("toy", p, a, b, n, 0, 0), n, "n numărat")
    if "emb" in toy:
        a, b, n, k = toy["emb"]
        audit(f"jucărie k={k} (a={a}, b={b})", Curve("toy2", p, a, b, n, 0, 0), n, "n numărat")
    print(Y("\n  Jucăriile se aprind, curbele reale stau curate. Metoda are dinți."))
    print(D("  Dar „curat“ înseamnă „n-am găsit“, nu „nu există“."))

# ---------------------------------------------------------------- 4
def m_seed():
    """Sensul FIPS 186-4 A.2.3: din seed → c = SHA-1(seed) → b²c ≡ −27 → b.
    Se compară b-ul derivat cu b-ul public. Nu se inversează nimic."""
    print(BOLD("\n[4] Proveniența seed-ului P-521"))
    c = P521
    print(f"  b public = {hx(c.b, 26)}")
    print(f"  condiție: b²c ≡ −27 (mod p), cu c = SHA-1(seed), c de 160 biți")

    X0 = (81007224 << 16) | 0x330E
    M = 1 << 48
    def stream():
        X = X0
        while True:
            X = (0x5DEECE66D * X + 0xB) % M
            yield X

    def mk(word_bits, where, rev):
        g = stream()
        def block():
            bits = ""
            while len(bits) < 160:
                v = next(g) >> (17 if word_bits == 31 else 16)
                bits += format(v & ((1 << word_bits) - 1), f"0{word_bits}b")
            sel = bits[:160] if where == "head" else bits[-160:]
            b = bytes(int(sel[i*8:i*8+8], 2) for i in range(20))
            return b[::-1] if rev else b
        return block

    variants = [
        ("31b/cap",     mk(31, "head", False)),
        ("31b/coadă",   mk(31, "tail", False)),
        ("32b/cap",     mk(32, "head", False)),
        ("31b/cap/rev", mk(31, "head", True)),
        ("32b/cap/rev", mk(32, "head", True)),
        ("32b/coadă",   mk(32, "tail", False)),
    ]
    N = 2500
    print(f"  încerc {len(variants)} convenții × {N} candidați…")
    for label, block in variants:
        t0 = time.time()
        for i in range(1, N + 1):
            ci = int.from_bytes(hashlib.sha1(block()).digest(), "big")
            if ci == 0 or ci >= c.p: continue
            b2 = (-27 * inv(ci, c.p)) % c.p
            y = pow(b2, (c.p + 1) // 4, c.p)
            if y * y % c.p != b2: continue
            if y == c.b or (c.p - y) % c.p == c.b:
                print(G(f"  GĂSIT: varianta „{label}“, candidatul #{i} ({time.time()-t0:.1f}s)"))
                print(f"  seed = {block().hex()}")
                print(f"  c    = {format(ci,'x')}  ({ci.bit_length()} biți)")
                print(f"  verificare b²c ≡ −27 (mod p): {G('✓') if (c.b*c.b % c.p)*ci % c.p == (-27) % c.p else R('✗')}")
                print(D("  Seed-ul e ieșire banală de lrand48, reprodusă din 1997.\n"
                        "  Nu putea ascunde ceva ales — dar nici nu dovedește că b-ul rezultat e tare."))
                return
        print(Y(f"    „{label}“: nimic în {N} ({time.time()-t0:.1f}s)"))
    print(Y("  Nicio variantă nu a nimerit. Convenția e alta sau seed-ul diferă."))

# ---------------------------------------------------------------- 5
def ecdsa_sign(msg, d, k, c=SECP256K1):
    z = int.from_bytes(hashlib.sha256(msg.encode()).digest(), "big") % c.n
    r = mul(k, c.G, c)[0] % c.n
    s = (inv(k, c.n) * (z + r * d)) % c.n
    return z, r, s

def m_nonce_reuse():
    print(BOLD("\n[5] Atac real: reutilizarea nonce-ului k în ECDSA (secp256k1)"))
    c = SECP256K1
    d_secret = rnd(c)                 # cheia privată reală a victimei
    k_reused = rnd(c)                 # GREȘEALA: același k pentru 2 semnături

    z1, r1, s1 = ecdsa_sign("plata 1 BTC -> Alice", d_secret, k_reused, c)
    z2, r2, s2 = ecdsa_sign("plata 2 BTC -> Bob",   d_secret, k_reused, c)

    print(f"  r1 == r2 ? {G('DA') if r1 == r2 else R('NU')}  ({hx(r1, 20)})")

    # Atacatorul NU știe d_secret și NU știe k_reused. Știe doar z1, z2, r, s1, s2.
    k_rec = ((z1 - z2) * inv((s1 - s2) % c.n, c.n)) % c.n
    d_rec = ((s1 * k_rec - z1) * inv(r1, c.n)) % c.n

    print(f"  d real      = {hx(d_secret, 26)}")
    print(f"  d recuperat = {hx(d_rec, 26)}")
    if d_rec == d_secret:
        print(G("  REZULTAT: cheie privată extrasă instant. Curba secp256k1 e curată; implementarea a greșit."))
    else:
        print(R("  eșec la recuperare"))

# ---------------------------------------------------------------- verdict
def m_verdict():
    print(BOLD("\n[ verdict ]"))
    print(f"  {G('da')}  backdoor NIST real există — Dual_EC_DRBG, rulat la [1]. Cere doi generatori.")
    print(f"  {G('da')}  pe un generator, alegerea e invariantă la automorfism [2]. ECDSA n-are unde ascunde un e.")
    print(f"  {Y('?')}  rămân parametrii. Auditul [3] îi măsoară contra claselor cunoscute: curați.")
    print(f"  {R('nu')} niciun test de aici nu sparge ECDLP.\n")
    print("  „100% backdoor în toate curbele NIST“ e prea tare. Corect:")
    print("  backdoor dovedit într-un mecanism NIST, zero în mecanismul pe care stă Bitcoin,")
    print("  și o zonă de încredere restrânsă la parametri pe care nimeni n-a închis-o.")
    print(D("  Singurul test care ar închide-o e un atac care rulează. Ăla nu se scrie în demo."))

MODS = {
    "0": m_hash,
    "1": m_dualec,
    "2": m_invar,
    "3": m_audit,
    "4": m_seed,
    "5": m_nonce_reuse,
    "v": m_verdict,
}

def main():
    args = sys.argv[1:] or ["all"]
    if args[0] in ("-h", "--help", "help"):
        print(__doc__); return
    print(B("=" * 62)); print(B(" btc_lab — laborator backdoor curbe NIST")); print(B("=" * 62))
    selftest()
    if "all" in args:
        for m in (m_hash, m_dualec, m_invar, m_audit, m_seed, m_nonce_reuse): m()
        m_verdict()
    else:
        for a in args:
            if a not in MODS: print(R(f"modul necunoscut: {a}")); sys.exit(1)
            MODS[a]()
    print()

if __name__ == "__main__":
    main()