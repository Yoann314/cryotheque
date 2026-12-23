"""Certificat HTTPS signé par lui-même (courbe P-256), fabriqué sur ce poste sans dépendance.

Il chiffre l'échange entre l'ordinateur et les téléphones du laboratoire. Personne ne s'en porte garant :
le téléphone le signale une fois, au premier accès.
"""
import base64
import datetime
import hashlib
import ipaddress
import secrets

P = 2**256 - 2**224 + 2**192 + 2**96 - 1
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
     0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)
JOURS = 397


def _somme(p, q):
    if p is None or q is None:
        return p or q
    if p[0] == q[0]:
        if (p[1] + q[1]) % P == 0:
            return None
        pente = 3 * (p[0] * p[0] - 1) * pow(2 * p[1], -1, P) % P    # a = −3
    else:
        pente = (q[1] - p[1]) * pow(q[0] - p[0], -1, P) % P
    x = (pente * pente - p[0] - q[0]) % P
    return x, (pente * (p[0] - x) - p[1]) % P


def _fois(k, p):
    total = None
    while k:
        if k & 1:
            total = _somme(total, p)
        p, k = _somme(p, p), k >> 1
    return total


def _der(genre, *morceaux):
    contenu = b"".join(morceaux)
    n = len(contenu)
    longueur = bytes([n]) if n < 128 else bytes([0x80 | (n.bit_length() + 7) // 8]) + n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([genre]) + longueur + contenu


def _entier(n):
    return _der(0x02, n.to_bytes(n.bit_length() // 8 + 1, "big"))


def _oid(texte):
    a, b, *suite = map(int, texte.split("."))
    octets = bytearray([a * 40 + b])
    for n in suite:
        morceaux = [n & 0x7F]
        while n := n >> 7:
            morceaux.append(0x80 | (n & 0x7F))
        octets += bytes(reversed(morceaux))
    return _der(0x06, bytes(octets))


def _suite(*morceaux):
    return _der(0x30, *morceaux)


def _bits(octets):
    return _der(0x03, b"\0", octets)


def _date(d):
    return _der(0x17, d.strftime("%y%m%d%H%M%SZ").encode())


def _pem(nom, der):
    lignes = base64.encodebytes(der).decode().replace("\n", "")
    return (f"-----BEGIN {nom}-----\n" + "\n".join(lignes[i:i + 64] for i in range(0, len(lignes), 64))
            + f"\n-----END {nom}-----\n")


def fabriquer(adresses, nom="Cryotheque", maintenant=None):
    """Texte PEM : la clé privée puis son certificat, valable pour ces adresses IP ou noms de machine."""
    maintenant = maintenant or datetime.datetime.now(datetime.timezone.utc)
    prive = secrets.randbelow(N - 1) + 1
    x, y = _fois(prive, G)
    public = b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big")
    courbe, signature = _oid("1.2.840.10045.3.1.7"), _suite(_oid("1.2.840.10045.4.3.2"))
    sujet = _suite(_der(0x31, _suite(_oid("2.5.4.3"), _der(0x0C, nom.encode()))))
    noms = []
    for adresse in adresses:
        try:
            noms.append(_der(0x87, ipaddress.ip_address(adresse).packed))
        except ValueError:
            noms.append(_der(0x82, adresse.encode("ascii")))
    extensions = _der(0xA3, _suite(
        _suite(_oid("2.5.29.17"), _der(0x04, _suite(*noms))),
        _suite(_oid("2.5.29.37"), _der(0x04, _suite(_oid("1.3.6.1.5.5.7.3.1"))))))
    a_signer = _suite(
        _der(0xA0, _entier(2)), _entier(secrets.randbits(120) | 1), signature, sujet,
        _suite(_date(maintenant - datetime.timedelta(days=1)), _date(maintenant + datetime.timedelta(days=JOURS))),
        sujet, _suite(_suite(_oid("1.2.840.10045.2.1"), courbe), _bits(public)), extensions)
    empreinte = int.from_bytes(hashlib.sha256(a_signer).digest(), "big")
    r = s = 0
    while not r or not s:
        k = secrets.randbelow(N - 1) + 1
        r = _fois(k, G)[0] % N
        s = pow(k, -1, N) * (empreinte + r * prive) % N
    certificat = _suite(a_signer, signature, _bits(_suite(_entier(r), _entier(s))))
    cle = _suite(_entier(1), _der(0x04, prive.to_bytes(32, "big")), _der(0xA0, courbe), _der(0xA1, _bits(public)))
    return _pem("EC PRIVATE KEY", cle) + _pem("CERTIFICATE", certificat)
