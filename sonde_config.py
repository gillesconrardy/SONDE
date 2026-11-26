"""
SONDE by QITO — configuration, dossier de données et licence.

· Dossier de données : variable d'environnement SONDE_DATA (posée par le service Windows installé),
  sinon le dossier de l'application (mode développement).
· Configuration : config.json dans le dossier de données. Le mot de passe SQL y est chiffré avec la
  protection de données de Windows (DPAPI, portée « machine ») : il n'est lisible que sur ce serveur.
  En mode développement, l'ancien fichier .streamlit/secrets.toml reste accepté.
· Licence : clé signée par QITO (Ed25519). La clé publique est lue dans licence_publique.txt, livré avec
  l'application ; sans ce fichier (développement), aucune licence n'est demandée.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import sys
from datetime import date
from pathlib import Path

VERSION = "1.0.6"
ICI = Path(__file__).parent
DONNEES = Path(os.environ.get("SONDE_DATA") or ICI)
INSTALLE = bool(os.environ.get("SONDE_DATA"))          # lancé par le service de l'installateur
DONNEES.mkdir(parents=True, exist_ok=True)
FICHIER_CONFIG = DONNEES / "config.json"
FICHIER_CLE_PUBLIQUE = ICI / "licence_publique.txt"


# --------------------------------------------------------------------------- chiffrement DPAPI (Windows)

def _dpapi(donnees: bytes, chiffrer: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    entree = BLOB(len(donnees), ctypes.cast(ctypes.create_string_buffer(donnees, len(donnees)), ctypes.POINTER(ctypes.c_char)))
    sortie = BLOB()
    MACHINE = 0x4                                   # CRYPTPROTECT_LOCAL_MACHINE : lisible par le service comme par l'admin
    f = ctypes.windll.crypt32.CryptProtectData if chiffrer else ctypes.windll.crypt32.CryptUnprotectData
    args = (ctypes.byref(entree), None, None, None, None, MACHINE, ctypes.byref(sortie)) if chiffrer else \
           (ctypes.byref(entree), None, None, None, None, 0, ctypes.byref(sortie))
    if not f(*args):
        raise OSError("DPAPI : opération refusée")
    try:
        return ctypes.string_at(sortie.pbData, sortie.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(sortie.pbData)


def chiffrer(texte: str) -> str:
    if sys.platform == "win32":
        return "dpapi:" + base64.b64encode(_dpapi(texte.encode("utf-8"), True)).decode()
    return "clair:" + base64.b64encode(texte.encode("utf-8")).decode()     # hors Windows (tests uniquement)


def dechiffrer(valeur: str) -> str:
    genre, _, b64 = str(valeur or "").partition(":")
    brut = base64.b64decode(b64)
    if genre == "dpapi":
        return _dpapi(brut, False).decode("utf-8")
    if genre == "clair":
        return brut.decode("utf-8")
    raise ValueError("mot de passe chiffré illisible")


# --------------------------------------------------------------------------- configuration

def lire_config(secrets=None) -> dict | None:
    """{"sqlserver": {...}, "mercator": {...}, "client": str, "licence": str} ou None si rien n'est configuré."""
    if FICHIER_CONFIG.exists():
        c = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8"))
        sql = dict(c.get("sqlserver", {}))
        if sql.get("mot_de_passe_chiffre"):
            sql["mot_de_passe"] = dechiffrer(sql.pop("mot_de_passe_chiffre"))
        return {"sqlserver": sql, "mercator": dict(c.get("mercator", {})), "client": c.get("client", ""),
                "licence": c.get("licence", ""), "source": "config"}
    if not INSTALLE and secrets is not None:          # développement : ancien secrets.toml
        try:
            return {"sqlserver": dict(secrets["sqlserver"]), "mercator": dict(secrets.get("mercator", {})),
                    "client": "", "licence": "", "source": "secrets"}
        except Exception:
            return None
    return None


def ecrire_config(sqlserver: dict, mercator: dict | None = None, client: str | None = None, licence: str | None = None):
    ancien = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8")) if FICHIER_CONFIG.exists() else {}
    sql = {k: v for k, v in sqlserver.items() if k != "mot_de_passe"}
    if sqlserver.get("mot_de_passe"):
        sql["mot_de_passe_chiffre"] = chiffrer(sqlserver["mot_de_passe"])
    elif ancien.get("sqlserver", {}).get("mot_de_passe_chiffre") and not sqlserver.get("auth_windows"):
        sql["mot_de_passe_chiffre"] = ancien["sqlserver"]["mot_de_passe_chiffre"]
    nouveau = {"version": VERSION, "sqlserver": sql,
               "mercator": mercator if mercator is not None else ancien.get("mercator", {}),
               "client": client if client is not None else ancien.get("client", ""),
               "licence": licence if licence is not None else ancien.get("licence", "")}
    tmp = FICHIER_CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(nouveau, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, FICHIER_CONFIG)


def maj_config(**champs):
    c = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8"))
    c.update(champs)
    tmp = FICHIER_CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, FICHIER_CONFIG)


def id_machine() -> str:
    """Identifiant stable du serveur (MachineGuid de Windows), affiché pour les licences liées à une machine."""
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                                0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                return str(winreg.QueryValueEx(k, "MachineGuid")[0]).upper()
        except Exception:
            pass
    return hashlib.sha256(platform.node().encode()).hexdigest()[:32].upper()


# --------------------------------------------------------------------------- Ed25519 (RFC 8032), vérification sans dépendance

_p = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_d = -121665 * pow(121666, _p - 2, _p) % _p
_I = pow(2, (_p - 1) // 4, _p)


def _xr(y):
    xx = (y * y - 1) * pow(_d * y * y + 1, _p - 2, _p)
    x = pow(xx, (_p + 3) // 8, _p)
    if (x * x - xx) % _p:
        x = x * _I % _p
    if x % 2:
        x = _p - x
    return x


_By = 4 * pow(5, _p - 2, _p) % _p
_B = (_xr(_By), _By, 1, _xr(_By) * _By % _p)


def _add(P, Q):
    A = (P[1] - P[0]) * (Q[1] - Q[0]) % _p
    B = (P[1] + P[0]) * (Q[1] + Q[0]) % _p
    C = 2 * P[3] * Q[3] * _d % _p
    D = 2 * P[2] * Q[2] % _p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % _p, G * H % _p, F * G % _p, E * H % _p)


def _mul(s, P):
    Q = (0, 1, 1, 0)
    while s:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q


def _eq(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % _p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % _p == 0


def _comp(P):
    zi = pow(P[2], _p - 2, _p)
    x, y = P[0] * zi % _p, P[1] * zi % _p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _decomp(s):
    y = int.from_bytes(s, "little")
    signe = y >> 255
    y &= (1 << 255) - 1
    if y >= _p:
        return None
    xx = (y * y - 1) * pow(_d * y * y + 1, _p - 2, _p) % _p
    x = pow(xx, (_p + 3) // 8, _p)
    if (x * x - xx) % _p:
        x = x * _I % _p
    if (x * x - xx) % _p:
        return None
    if x == 0 and signe:
        return None
    if (x & 1) != signe:
        x = _p - x
    return (x, y, 1, x * y % _p)


def _h(m):
    return int.from_bytes(hashlib.sha512(m).digest(), "little")


def ed25519_publique(secret: bytes) -> bytes:
    h = hashlib.sha512(secret).digest()
    a = int.from_bytes(h[:32], "little") & ((1 << 254) - 8) | (1 << 254)
    return _comp(_mul(a, _B))


def ed25519_signer(secret: bytes, msg: bytes) -> bytes:
    h = hashlib.sha512(secret).digest()
    a = int.from_bytes(h[:32], "little") & ((1 << 254) - 8) | (1 << 254)
    A = _comp(_mul(a, _B))
    r = _h(h[32:] + msg) % _L
    R = _comp(_mul(r, _B))
    s = (r + _h(R + A + msg) * a) % _L
    return R + int.to_bytes(s, 32, "little")


def ed25519_verifier(publique: bytes, msg: bytes, sig: bytes) -> bool:
    if len(publique) != 32 or len(sig) != 64:
        return False
    A, R = _decomp(publique), _decomp(sig[:32])
    if not A or not R:
        return False
    s = int.from_bytes(sig[32:], "little")
    if s >= _L:
        return False
    k = _h(sig[:32] + publique + msg) % _L
    return _eq(_mul(s, _B), _add(R, _mul(k, A)))


# --------------------------------------------------------------------------- licence

def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(t: str) -> bytes:
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


def cle_publique() -> bytes | None:
    try:
        return bytes.fromhex(FICHIER_CLE_PUBLIQUE.read_text(encoding="utf-8").strip())
    except Exception:
        return None


def licence_requise() -> bool:
    """Licence demandée seulement pour une installation (service) livrée avec la clé publique QITO."""
    return INSTALLE and cle_publique() is not None


def creer_licence(secret: bytes, client: str, expire: str | None = None, machine: str | None = None) -> str:
    charge = {"v": 1, "client": client, "emise": date.today().isoformat(), "expire": expire or None, "machine": machine or None}
    m = json.dumps(charge, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return "SONDE1-" + _b64(m) + "." + _b64(ed25519_signer(secret, m))


def verifier_licence(cle: str) -> dict:
    """{"ok": bool, "motif": str, "client", "expire", "machine"}."""
    pub = cle_publique()
    if pub is None or not INSTALLE:
        return {"ok": True, "motif": "aucune licence demandée (développement)", "client": "", "expire": None, "machine": None}
    cle = "".join(str(cle or "").split())
    if not cle.startswith("SONDE1-") or "." not in cle:
        return {"ok": False, "motif": "clé absente ou mal copiée"}
    try:
        corps, sig = cle[7:].split(".", 1)
        m = _unb64(corps)
        if not ed25519_verifier(pub, m, _unb64(sig)):
            return {"ok": False, "motif": "clé invalide (signature incorrecte)"}
        c = json.loads(m)
    except Exception:
        return {"ok": False, "motif": "clé illisible"}
    res = {"client": c.get("client", ""), "expire": c.get("expire"), "machine": c.get("machine"), "emise": c.get("emise")}
    if c.get("machine") and str(c["machine"]).upper() != id_machine():
        return {"ok": False, "motif": "clé émise pour un autre serveur", **res}
    if c.get("expire") and date.fromisoformat(c["expire"]) < date.today():
        return {"ok": False, "motif": f"licence expirée depuis le {date.fromisoformat(c['expire']):%d/%m/%Y}", **res}
    return {"ok": True, "motif": "licence valide", **res}
