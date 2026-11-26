"""
SONDE by QITO — mode DÉMO : une fausse base Mercator, entièrement générée, pour montrer l'application sans SQL Server.

Activé quand le fichier MODE_DEMO est présent à côté de app.py (ou SONDE_DEMO=1).
app.py ne change pas : sa fonction query() envoie ici chaque requête, et on y répond avec des tables
pandas fabriquées (utilisateurs, sessions, verrous, pièces, caisse, audit, santé du serveur…).
Toutes les données sont fictives : noms, sociétés, montants et postes inventés.
"""

from __future__ import annotations

import random
import re
from datetime import date, datetime, timedelta

import pandas as pd

# --------------------------------------------------------------------------- personnages et décor (fictifs)

UTILISATEURS = [  # (code, nom, niveau, poste principal)
    ("SMA", "Sophie Martin", 9, "BUREAU-01"), ("LDU", "Lucas Dubois", 7, "CAISSE-01"),
    ("ELA", "Emma Lambert", 5, "CAISSE-02"), ("NPE", "Noah Peeters", 5, "MAGASIN-01"),
    ("LJA", "Léa Janssens", 3, "CAISSE-03"), ("HMA", "Hugo Maes", 6, "COMPTA-01"),
    ("CWI", "Chloé Willems", 4, "MAGASIN-02"), ("LCL", "Louis Claes", 2, "DEPOT-01"),
    ("MGO", "Manon Goossens", 8, "BUREAU-02"), ("AWO", "Arthur Wouters", 1, "DEPOT-02"),
    ("JME", "Julie Mertens", 3, "CAISSE-04"), ("TDE", "Thomas Dupont", 4, "MAGASIN-03"),
]
CLIENTS = ["Boulangerie Lemaire", "Garage Delvaux", "Pharmacie du Parc", "Fleurs & Co", "Brasserie de la Gare",
           "Menuiserie Hennaut", "Cabinet Dr Collard", "École Saint-Joseph", "Atelier Lambotte", "Traiteur Bruyère",
           "Hôtel des Ardennes", "Quincaillerie Renard", "Studio Pixel", "Ferme du Moulin", "Librairie Polar",
           "Clinique Vétérinaire Nord", "Agence Horizon", "Transports Mathieu", "Salon Élégance", "Club de Tennis"]
ARTICLES = [("Câble HDMI 2 m", 9.9, 4.1), ("Souris sans fil", 24.9, 11.5), ("Clavier AZERTY", 34.9, 16.2),
            ("Écran 24 pouces", 149.0, 98.0), ("Cartouche noire XL", 39.9, 21.0), ("Ramette A4 500 f.", 6.5, 3.9),
            ("Disque SSD 1 To", 89.0, 58.0), ("Casque audio", 59.0, 27.5), ("Webcam HD", 49.0, 23.0),
            ("Chargeur USB-C", 19.9, 7.8), ("Imprimante laser", 229.0, 161.0), ("Clé USB 64 Go", 12.9, 5.2),
            ("Hub USB 4 ports", 22.0, 9.5), ("Tapis de souris", 7.9, 2.1), ("Routeur Wi-Fi 6", 119.0, 74.0)]
JOURNAUX = [  # (JOURNAL, MODULE, TYPE, CREDIT, LIBELLE)
    ("1Fact", 1, 1, 0, "Factures de vente"), ("1Tick", 1, 1, 0, "Tickets de caisse"), ("1NC", 1, 1, 1, "Notes de crédit"),
    ("1Livr", 1, 2, 0, "Bons de livraison"), ("1Comm", 1, 3, 0, "Commandes clients"), ("1Devi", 1, 4, 0, "Devis"),
    ("2Fact", 2, 1, 0, "Factures d'achat"), ("2Comm", 2, 3, 0, "Commandes fournisseurs"), ("7Inv", 7, 0, 0, "Inventaires"),
]
MODES_PAIEM = {1: "Espèces", 2: "Bancontact", 3: "Carte de crédit", 4: "Virement", 5: "Bon cadeau"}
VERSION_MERCATOR = "10.10.2.1"

COLONNES = {  # colonnes de la fausse base Mercator (INFORMATION_SCHEMA)
    "USERS": ["ID", "CODE", "NOM", "NIVEAU"],
    "SESSIONS": ["IDTY", "ID", "NOM", "MACHINE", "MACHINE2", "IP", "MOMENT", "INACTIF", "COMPTA", "GESCOM", "SPID", "VERSIONS"],
    "SESSIONS_LOG": ["ID", "NOM", "MACHINE", "MACHINE2", "SPID", "INACTIF", "CONNEXION", "MOMENT"],
    "DOCLOCK": ["IDENT", "ACTION", "SPID"],
    "SEQUENC": ["JOURNAL", "MODULE", "TYPE", "CREDIT", "LIBELLE"],
    "PIEDS_V": ["ID", "JOURNAL", "PIECE", "DATE", "HEURE", "ID_CLI", "ID_USER", "TOT_TTC_DV", "DATE_MODIF"],
    "PIEDS_A": ["ID", "JOURNAL", "PIECE", "DATE", "HEURE", "ID_FOU", "ID_USER"],
    "LIGNES_V": ["ID", "JOURNAL", "PIECE", "ID_ARTICLE", "DESIGNATIO", "Q", "PU", "REMISE", "TOTAL", "S_PRA", "CHANGE_PU",
                 "TARIF", "ID_PROMO", "COEF_U", "DATE_MODIF"],
    "STOCK": ["S_ID", "S_MODELE", "S_PRIX_HT", "S_MODIF", "S_ID_USER2"],
    "CLI": ["C_ID", "C_NOM", "C_MODIF"],
    "FOU": ["F_ID", "F_NOM"],
    "HISCAISS": ["ID", "JOURNAL", "PIECE", "ANNULATION", "DATE", "HEURE", "TYPE_PAIEM", "SOLDE", "ID_USER", "MACHINE", "ORDRE"],
    "PAIEM": ["NTYPE", "LIBELLE_F"],
    "AUDITING": ["IDTY", "TABLENAME", "ROWID", "COLNAME", "ACTION", "USER_ID", "USERNAME", "OLDVALUE", "NEWVALUE", "MOMENT"],
    "CTL": ["ID", "MODULE", "NAME", "PAGE", "LIBELLEF", "SOURCE", "CLASSE", "NIVEAU", "NIVEAU2", "VISIBLE"],
}


def _id(r: random.Random) -> str:
    return "".join(r.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in range(10))


def _hms(d: datetime) -> str:
    return d.strftime("%H:%M:%S")


# --------------------------------------------------------------------------- la fausse base (refaite chaque jour)

class Base:
    def __init__(self, jour: date):
        r = random.Random(jour.toordinal())
        self.r = r
        self.jour = jour
        self.t0 = datetime.combine(jour, datetime.min.time())
        self._users(r)
        self._clients(r)
        self._historique(r)
        self._pieces(r)
        self._caisse(r)
        self._prix(r)
        self._audit(r)
        self._ctl(r)

    # -- utilisateurs
    def _users(self, r):
        self.users = pd.DataFrame([{"ID": _id(r), "CODE": c, "NOM": n, "NIVEAU": nv, "poste": p}
                                   for c, n, nv, p in UTILISATEURS])
        self.uid = dict(zip(self.users["NOM"], self.users["ID"]))

    def _clients(self, r):
        self.cli = pd.DataFrame([{"C_ID": f"C{1000 + i}", "C_NOM": n} for i, n in enumerate(CLIENTS)])
        self.stock = pd.DataFrame([{"S_ID": f"A{2000 + i}", "S_MODELE": a, "S_PRIX_HT": pv, "pra": pa}
                                   for i, (a, pv, pa) in enumerate(ARTICLES)])
        self.fou = pd.DataFrame([{"F_ID": f"F{300 + i}", "F_NOM": n} for i, n in
                                 enumerate(["Distri-Tech", "Bureau Plus", "InfoGros Benelux", "Papeterie Centrale"])])

    # -- historique des connexions (60 jours ouvrables) : ON le matin, OFF le soir, parfois une pause
    def _historique(self, r):
        lignes = []
        for d in range(60, 0, -1):
            j = self.t0 - timedelta(days=d)
            if j.weekday() == 6 or (j.weekday() == 5 and r.random() < .6):
                continue
            for _, u in self.users.iterrows():
                if r.random() < .18:
                    continue
                spid = r.randint(52, 140)
                deb = j + timedelta(hours=r.choice([7, 8, 8, 8, 9, 9, 10]), minutes=r.randint(0, 59))
                fin = deb + timedelta(hours=r.uniform(3, 9))
                lignes += [(u, "ON", deb, spid), (u, "OFF", fin, spid)]
                if r.random() < .35:
                    deb2 = fin + timedelta(minutes=r.randint(30, 90))
                    if deb2.hour < 19:
                        lignes += [(u, "ON", deb2, spid + 1), (u, "OFF", deb2 + timedelta(hours=r.uniform(1, 2.5)), spid + 1)]
        # aujourd'hui : les connexions des sessions encore ouvertes
        self.sessions = self._sessions(r)
        for s in self.sessions.itertuples():
            u = self.users[self.users["ID"] == s.ID]
            if len(u):
                lignes.append((u.iloc[0], "ON", s.MOMENT, s.SPID))
        # quelques sorties de la matinée
        for u in self.users.sample(3, random_state=r.randint(0, 9999)).itertuples():
            deb = self.t0 + timedelta(hours=7, minutes=r.randint(30, 59))
            lignes += [(self.users.loc[u.Index], "ON", deb, 61), (self.users.loc[u.Index], "OFF", deb + timedelta(minutes=r.randint(20, 80)), 61)]
        now = datetime.now()
        self.log = pd.DataFrame([{"ID": u["ID"], "NOM": u["NOM"], "MACHINE": u["poste"], "MACHINE2": u["poste"], "SPID": spid,
                                  "INACTIF": 0, "CONNEXION": c, "MOMENT": m} for u, c, m, spid in lignes if m <= now])
        self.log = self.log.sort_values("MOMENT").reset_index(drop=True)

    def _sessions(self, r):
        now = datetime.now()
        rows, spids = [], iter(r.sample(range(53, 140), 40))
        presents = [u for u in self.users.itertuples() if u.CODE not in ("AWO", "LCL")]
        for i, u in enumerate(presents):
            debut = now - timedelta(minutes=r.randint(12, 420))
            ouverture = now.replace(hour=7, minute=40, second=0, microsecond=0)
            if now > ouverture + timedelta(minutes=30) and debut < ouverture:      # personne avant l'ouverture du magasin
                debut = ouverture + timedelta(minutes=r.randint(0, 25))
            if u.CODE == "LDU":                        # session ouverte depuis hier soir : alerte hors horaires
                debut = (now - timedelta(days=1)).replace(hour=21, minute=47, second=12)
            inactif = 1 if u.CODE in ("CWI", "TDE") else 0
            rows.append({"IDTY": 9000 + i, "ID": u.ID, "NOM": u.NOM, "MACHINE": u.poste, "MACHINE2": u.poste,
                         "IP": f"192.168.1.{20 + i}", "MOMENT": debut, "INACTIF": inactif, "COMPTA": int(u.CODE in ("HMA", "SMA", "MGO")),
                         "GESCOM": 1, "SPID": next(spids), "VERSIONS": VERSION_MERCATOR if u.CODE != "JME" else "10.9.4.0"})
        # même utilisateur sur deux postes
        u = self.users[self.users["CODE"] == "ELA"].iloc[0]
        rows.append({"IDTY": 9100, "ID": u.ID, "NOM": u.NOM, "MACHINE": "CAISSE-05", "MACHINE2": "CAISSE-05", "IP": "192.168.1.61",
                     "MOMENT": now - timedelta(minutes=37), "INACTIF": 0, "COMPTA": 0, "GESCOM": 1, "SPID": next(spids),
                     "VERSIONS": VERSION_MERCATOR})
        # session fantôme (le poste a planté : le SPID n'existe plus sur le serveur)
        u = self.users[self.users["CODE"] == "NPE"].iloc[0]
        self.spid_fantome = next(spids)
        rows.append({"IDTY": 9101, "ID": u.ID, "NOM": u.NOM, "MACHINE": "MAGASIN-04", "MACHINE2": "MAGASIN-04", "IP": "192.168.1.62",
                     "MOMENT": now - timedelta(hours=26), "INACTIF": 1, "COMPTA": 0, "GESCOM": 1, "SPID": self.spid_fantome,
                     "VERSIONS": VERSION_MERCATOR})
        return pd.DataFrame(rows)

    # -- pièces de vente et d'achat
    def _pieces(self, r):
        now = datetime.now()
        pv, num = [], {j[0]: 120000 + r.randint(0, 900) for j in JOURNAUX}
        for d in range(45, -1, -1):
            j = self.t0 - timedelta(days=d)
            if j.weekday() == 6:
                continue
            for journal, n in (("1Tick", r.randint(25, 45)), ("1Fact", r.randint(4, 10)), ("1Livr", r.randint(1, 4)),
                               ("1Comm", r.randint(0, 3)), ("1Devi", r.randint(0, 3)), ("1NC", r.randint(0, 1))):
                for _ in range(n):
                    m = j + timedelta(hours=r.randint(8, 18), minutes=r.randint(0, 59), seconds=r.randint(0, 59))
                    if m > now:
                        continue
                    num[journal] += 1
                    u = self.users.iloc[r.randrange(len(self.users))]
                    pv.append({"ID": _id(r), "JOURNAL": journal, "PIECE": num[journal], "DATE": j, "HEURE": _hms(m), "moment": m,
                               "ID_CLI": "" if journal == "1Tick" else self.cli.iloc[r.randrange(len(self.cli))]["C_ID"],
                               "ID_USER": u["ID"], "TOT_TTC_DV": round(r.uniform(8, 900), 2)})
        self.pv = pd.DataFrame(pv)
        pa = []
        for _ in range(r.randint(2, 5)):
            m = self.t0 + timedelta(hours=r.randint(8, 11), minutes=r.randint(0, 59))
            if m <= now:
                num["2Fact"] += 1
                pa.append({"JOURNAL": "2Fact", "PIECE": num["2Fact"], "DATE": self.t0, "HEURE": _hms(m)})
        self.pa = pd.DataFrame(pa, columns=["JOURNAL", "PIECE", "DATE", "HEURE"])
        # verrous : documents ouverts en ce moment dans Mercator
        locks = []
        ouv = self.pv[self.pv["DATE"] == self.t0].tail(12)
        sess = self.sessions[self.sessions["SPID"] != self.spid_fantome]
        for k, p in enumerate(ouv.itertuples()):
            s = sess.iloc[k % len(sess)]
            if k % 3 == 2:
                continue
            locks.append({"IDENT": _id(r) + p.JOURNAL.ljust(5) + str(p.PIECE), "ACTION": "MODIF", "SPID": s.SPID})
        s = sess[sess["NOM"] == "Hugo Maes"]
        for k in range(3):                                         # beaucoup de documents ouverts par la même personne
            p = self.pv[self.pv["JOURNAL"] == "1Fact"].iloc[-(k + 2)]
            locks.append({"IDENT": _id(r) + "1Fact" + str(p.PIECE), "ACTION": "MODIF", "SPID": int(s.iloc[0].SPID) if len(s) else 60})
        p = self.pv[self.pv["JOURNAL"] == "1Comm"].iloc[-1]
        locks.append({"IDENT": _id(r) + "1Comm" + str(p.PIECE), "ACTION": "MODIF", "SPID": 211})   # verrou orphelin
        self.locks = pd.DataFrame(locks)

    # -- caisse (HISCAISS) : paiements, et quelques annulations à examiner
    def _caisse(self, r):
        hc, ordre = [], 0
        tick = self.pv[(self.pv["JOURNAL"] == "1Tick") & (self.pv["DATE"] >= self.t0 - timedelta(days=30))]
        for p in tick.itertuples():
            ordre += 1
            hc.append({"JOURNAL": p.JOURNAL, "PIECE": p.PIECE, "ANNULATION": 0, "DATE": p.DATE, "HEURE": p.HEURE,
                       "TYPE_PAIEM": r.choice([1, 2, 2, 2, 3]), "SOLDE": p.TOT_TTC_DV, "ID_USER": p.ID_USER,
                       "MACHINE": self._poste(p.ID_USER), "ORDRE": ordre})
        suspects = {"Léa Janssens": 6, "Julie Mertens": 3, "Lucas Dubois": 2, "Emma Lambert": 1}
        sup = []
        for nom, n in suspects.items():
            uid = self.uid[nom]
            mes = [x for x in hc if x["ID_USER"] == uid and x["ANNULATION"] == 0]
            for x in r.sample(mes, min(n, len(mes))):
                h = (datetime.strptime(x["HEURE"], "%H:%M:%S") + timedelta(minutes=r.randint(2, 25))).strftime("%H:%M:%S")
                ordre += 1
                hc.append({**x, "ANNULATION": 1, "SOLDE": -x["SOLDE"], "HEURE": h, "ORDRE": ordre})   # contre-passation
                if r.random() < .45 or nom == "Léa Janssens" and len(sup) < 2:
                    sup.append((x["JOURNAL"], x["PIECE"]))       # ticket supprimé : pas de nouveau paiement
                else:
                    ordre += 1
                    nv = round(x["SOLDE"] * r.choice([.5, .7, .8, .9]), 2)
                    hc.append({**x, "ANNULATION": 0, "SOLDE": nv, "HEURE": h, "TYPE_PAIEM": r.choice([1, 1, 2]), "ORDRE": ordre})
        self.hc = pd.DataFrame(hc)
        if sup:
            k = pd.MultiIndex.from_tuples(sup)
            self.pv = self.pv[~pd.MultiIndex.from_frame(self.pv[["JOURNAL", "PIECE"]]).isin(k)].reset_index(drop=True)

    def _poste(self, uid) -> str:
        u = self.users[self.users["ID"] == uid]
        return u.iloc[0]["poste"] if len(u) else ""

    # -- lignes de vente à prix anormal
    def _prix(self, r):
        rows = []
        lv = self.pv[self.pv["JOURNAL"].isin(["1Fact", "1Livr", "1Tick"]) & (self.pv["DATE"] >= self.t0 - timedelta(days=30))]
        for p in lv.sample(min(28, len(lv)), random_state=r.randint(0, 9999)).itertuples():
            a = self.stock.iloc[r.randrange(len(self.stock))]
            cas = r.choice(["art", "art", "pra", "force", "art_force"])
            pu = round(a.S_PRIX_HT * (r.uniform(.55, .9) if cas.startswith("art") else r.uniform(.95, 1)), 2)
            rem = r.choice([0, 0, 5, 10]) if cas != "pra" else r.choice([45, 50, 60])
            q = r.randint(1, 6)
            net = round(pu * (1 - rem / 100), 2)
            rows.append({"journal": p.JOURNAL, "piece": p.PIECE, "date_p": p.DATE, "utilisateur": self._nom(p.ID_USER),
                         "article": a.S_ID, "designation": a.S_MODELE, "q": float(q), "pu": pu, "remise": float(rem), "pu_net": net,
                         "prix_art": a.S_PRIX_HT, "pra": a.pra, "force_pu": int("force" in cas),
                         "sous_art": int(pu < a.S_PRIX_HT * .99), "sous_pra": int(net < a.pra)})
        self.prix = pd.DataFrame(rows)

    def _nom(self, uid) -> str:
        u = self.users[self.users["ID"] == uid]
        return u.iloc[0]["NOM"] if len(u) else str(uid)

    # -- AUDITING : champs modifiés dans Mercator
    def _audit(self, r):
        rows, idty, now = [], 50000, datetime.now()
        modeles = [
            ("CLI", lambda: self.cli.iloc[r.randrange(len(self.cli))]["C_ID"],
             [("C_TEL", lambda: f"04{r.randint(10, 99)} {r.randint(10, 99)} {r.randint(10, 99)} {r.randint(10, 99)}"),
              ("C_EMAIL", lambda: f"contact{r.randint(1, 99)}@exemple.be"), ("C_REMISE", lambda: str(r.choice([0, 5, 10, 15]))),
              ("C_ADRESSE", lambda: f"Rue {r.choice(['Haute', 'de la Station', 'du Moulin', 'Neuve'])} {r.randint(1, 120)}")]),
            ("STOCK", lambda: self.stock.iloc[r.randrange(len(self.stock))]["S_ID"],
             [("S_PRIX_HT", lambda: f"{r.uniform(5, 200):.2f}"), ("S_STOCK", lambda: str(r.randint(0, 80))),
              ("S_PRA", lambda: f"{r.uniform(2, 120):.2f}")]),
            ("PIEDS_V", lambda: self.pv.iloc[r.randrange(len(self.pv))]["ID"],
             [("TOT_TTC_DV", lambda: f"{r.uniform(10, 900):.2f}"), ("REMISE", lambda: str(r.choice([0, 5, 10, 20]))),
              ("ID_CLI", lambda: self.cli.iloc[r.randrange(len(self.cli))]["C_ID"])]),
            ("USERS", lambda: self.users.iloc[r.randrange(len(self.users))]["ID"],
             [("NIVEAU", lambda: str(r.randint(1, 9))), ("MOT_PASSE", lambda: "********")]),
            ("HISCAISS", lambda: _id(r), [("SOLDE", lambda: f"{r.uniform(5, 300):.2f}"), ("TYPE_PAIEM", lambda: str(r.randint(1, 5)))]),
        ]
        poids = [5, 6, 4, 1, 2]
        for d in range(13, -1, -1):
            j = self.t0 - timedelta(days=d)
            if j.weekday() == 6:
                continue
            for _ in range(r.randint(15, 45)):
                m = j + timedelta(hours=r.choice([8, 9, 9, 10, 10, 11, 13, 14, 14, 15, 16, 17]), minutes=r.randint(0, 59), seconds=r.randint(0, 59))
                if m > now:
                    continue
                t, rid, champs = r.choices(modeles, poids)[0]
                col, val = r.choice(champs)
                u = self.users.iloc[r.randrange(len(self.users))]
                act = r.choices(["UPDATE", "INSERT", "DELETE"], [12, 2, 1])[0]
                idty += 1
                rows.append({"IDTY": idty, "TABLENAME": t, "ROWID": str(rid()), "COLNAME": col, "ACTION": act, "USER_ID": u["ID"],
                             "USERNAME": u["NOM"], "OLDVALUE": None if act == "INSERT" else val(),
                             "NEWVALUE": None if act == "DELETE" else val(), "MOMENT": m})
        self.aud = pd.DataFrame(rows)

    # -- contrôles de Mercator et niveaux d'accès
    def _ctl(self, r):
        champs = [("Prix de vente", "S_PRIX_HT"), ("Prix d'achat", "S_PRA"), ("Remise client", "C_REMISE"), ("Limite de crédit", "C_CREDIT"),
                  ("Marge", "MARGE"), ("Coût de revient", "S_PRIX_REV"), ("Solde client", "C_SOLDE"), ("Compte bancaire", "C_BANQUE"),
                  ("Fournisseur principal", "S_ID_FOU"), ("Stock minimum", "S_MINI"), ("Suppression de pièce", "BTN_SUPPR"),
                  ("Annulation de ticket", "BTN_ANNUL"), ("Ouverture du tiroir", "BTN_TIROIR"), ("Clôture de caisse", "BTN_CLOTURE"),
                  ("Modification du prix", "PU"), ("Remise sur ligne", "REMISE"), ("Export comptable", "BTN_EXPORT"),
                  ("Paramètres société", "BTN_PARAM"), ("Gestion des utilisateurs", "BTN_USERS"), ("Statistiques de vente", "BTN_STATS")]
        modules = ["Stock", "Clients", "Ventes", "Caisse", "Comptabilité", "Outils"]
        rows = []
        for i in range(48):
            lib, src = champs[i % len(champs)]
            nv = r.choice([0, 0, 0, 2, 3, 4, 5, 6, 7, 8])
            rows.append({"ID": f"CTL{i:03d}", "Module": modules[i % len(modules)], "Controle": f"ed{src.title().replace('_', '')}{i}",
                         "Page": r.randint(1, 4), "Libelle": lib, "Source": src, "Classe": "TEdit",
                         "Niveau_voir": nv, "Niveau_modifier": min(9, nv + r.choice([0, 1, 2, 3])) if nv else r.choice([0, 0, 3, 5]),
                         "Visible": 1})
        self.ctl = pd.DataFrame(rows)


_BASE: Base | None = None


def base() -> Base:
    global _BASE
    if _BASE is None or _BASE.jour != date.today():
        _BASE = Base(date.today())
    return _BASE


# --------------------------------------------------------------------------- réponses aux requêtes de app.py

def _table(sql: str) -> str:
    m = re.search(r"FROM\s+\[\w+\]\.\[(\w+)\]", sql)
    return m.group(1).upper() if m else ""


def _jours(sql: str, defaut: int = 30) -> int:
    m = re.search(r"DATEADD\(day,\s*-(\d+),", sql)
    return int(m.group(1)) if m else defaut


def executer(sql: str, cle: str | None, params: dict) -> pd.DataFrame:
    """Réponse d'une requête de app.py, reconnue par sa clé ou par un motif de son texte."""
    b = base()
    now = datetime.now()
    s = " ".join(sql.split())

    if "HAS_PERMS_BY_NAME" in s:
        return pd.DataFrame({"ok": [1]})
    if "INFORMATION_SCHEMA.COLUMNS" in s:
        return pd.DataFrame({"c": [c.upper() for c in COLONNES.get(str(params.get("t", "")).upper(), [])]})
    if cle == "spids" or "is_user_process" in s:
        v = b.sessions[b.sessions["SPID"] != b.spid_fantome]
        return pd.DataFrame({"SPID": v["SPID"], "sql_machine": v["MACHINE"]})
    if cle == "sessions" or "AS Connecte_depuis" in s:
        return _sessions(b, now)
    if "AS Orphelin" in s:
        return _locks(b, now, s)
    if "AS Evenement" in s:
        return _log(b)
    if "AS total" in s and "MIN(MOMENT) AS debut" in s:
        on = b.log[b.log["CONNEXION"] == "ON"]
        return pd.DataFrame({"debut": [on["MOMENT"].min()], "fin": [on["MOMENT"].max()],
                             "jours": [on["MOMENT"].dt.date.nunique()], "total": [len(on)]})
    if "% 7 AS jour" in s:
        on = b.log[b.log["CONNEXION"] == "ON"].copy()
        on["jour"] = on["MOMENT"].dt.weekday
        on["d"] = on["MOMENT"].dt.date
        if "AS h" in s:
            on["h"] = on["MOMENT"].dt.hour
            g = on.groupby(["jour", "h"]).agg(n=("d", "size"), jours=("d", "nunique")).reset_index()
            return g
        return on.groupby("jour").agg(jours=("d", "nunique")).reset_index()
    if "DATEPART(hour, MOMENT) AS h" in s:
        on = b.log[b.log["CONNEXION"] == "ON"]
        return on.groupby(on["MOMENT"].dt.hour).size().rename_axis("h").reset_index(name="n")
    if "AS connexions" in s:
        return _actifs(b)
    if cle == "ventes" or "AS derniere" in s and "CAST(j.CREDIT AS int) AS credit" in s:
        return _ventes(b)
    if cle == "devis":
        return _devis(b, now)
    if "'pi' AS genre" in s or "'co' ELSE 'de'" in s:
        return _activite(b, s)
    if cle == "fraudes":
        return _annul(b, _jours(s))
    if cle == "fraudes_u":
        return _annul_users(b, _jours(s))
    if cle == "prix":
        return _prix_res(b, _jours(s))
    if cle == "audit":
        return _audit_agr(b, s)
    if cle == "audit_d":
        return _audit_det(b, s)
    if "AS k," in s and "AS l FROM" in s:
        return _libelles(b, _table(s), params)
    if "AS Niveau_voir" in s:
        return b.ctl.copy()
    if "AS Niveau FROM" in s:
        return b.users.rename(columns={"CODE": "Code", "NOM": "Nom", "NIVEAU": "Niveau"})[["ID", "Code", "Nom", "Niveau"]]
    if "COUNT(*) AS n FROM" in s and _table(s) == "USERS":
        return pd.DataFrame({"n": [len(b.users)]})
    if _table(s) == "USERS" and "SELECT TOP (:n) *" in s:
        return b.users.drop(columns=["poste"]).sort_values("NOM")
    r = _sante(s, now)
    if r is not None:
        return r
    raise RuntimeError("source non disponible dans la démo")


def _sessions(b: Base, now) -> pd.DataFrame:
    x = b.sessions.sort_values("MOMENT")
    return pd.DataFrame({"IDTY": x["IDTY"], "Utilisateur": x["NOM"], "Code": x["ID"].map(dict(zip(b.users["ID"], b.users["CODE"]))),
                         "ID_user": x["ID"], "Machine": x["MACHINE"], "Machine2": x["MACHINE2"], "IP": x["IP"],
                         "Connecte_depuis": x["MOMENT"], "Inactif": x["INACTIF"].astype(bool), "Compta": x["COMPTA"].astype(bool),
                         "Gescom": x["GESCOM"].astype(bool), "SPID": x["SPID"], "Version": x["VERSIONS"], "maintenant": now}).reset_index(drop=True)


def _locks(b: Base, now, s) -> pd.DataFrame:
    sess = b.sessions.set_index("SPID")
    jx = {j[0]: j for j in JOURNAUX}
    pv = b.pv.set_index(["JOURNAL", "PIECE"])
    rows = []
    for l in b.locks.itertuples():
        jr = l.IDENT[10:15].strip()
        num = l.IDENT[15:]
        so = sess.loc[l.SPID] if l.SPID in sess.index else None
        j = jx.get(jr)
        try:
            p = pv.loc[(jr, int(num))]
            dte, hre = p["DATE"], p["HEURE"]
        except Exception:
            dte, hre = None, None
        rows.append({"Document": l.IDENT, "Journal": jr, "Module_journal": j[1] if j else None, "Type_journal": j[2] if j else None,
                     "Credit_journal": j[3] if j else None, "Numero": num, "Libelle_journal": j[4] if j else None,
                     "Date_doc": dte, "Heure_doc": hre, "Action": l.ACTION, "SPID": l.SPID,
                     "Utilisateur": so["NOM"] if so is not None else None, "Machine": so["MACHINE"] if so is not None else None,
                     "Session_depuis": so["MOMENT"] if so is not None else None, "Orphelin": int(so is None), "maintenant": now})
    df = pd.DataFrame(rows)
    garde = [c for c in df.columns if re.search(rf"AS {c}\b", s)]
    return df[garde]


def _log(b: Base) -> pd.DataFrame:
    x = b.log.sort_values("MOMENT", ascending=False)
    return pd.DataFrame({"Moment": x["MOMENT"], "Evenement": x["CONNEXION"], "Utilisateur": x["NOM"],
                         "Code": x["ID"].map(dict(zip(b.users["ID"], b.users["CODE"]))), "Machine": x["MACHINE"],
                         "Machine2": x["MACHINE2"], "SPID": x["SPID"], "Inactif": x["INACTIF"].astype(bool)}).reset_index(drop=True)


def _actifs(b: Base) -> pd.DataFrame:
    x = b.log.sort_values("MOMENT")
    out = []
    for nom, g in x.groupby("NOM"):
        g = g.reset_index(drop=True)
        minutes = 0
        for i in range(len(g) - 1):
            if g.loc[i, "CONNEXION"] == "ON" and g.loc[i + 1, "CONNEXION"] == "OFF":
                minutes += int((g.loc[i + 1, "MOMENT"] - g.loc[i, "MOMENT"]).total_seconds() // 60)
        out.append({"Utilisateur": nom, "connexions": int((g["CONNEXION"] == "ON").sum()), "minutes": minutes, "derniere": g["MOMENT"].max()})
    return pd.DataFrame(out).sort_values("connexions", ascending=False).head(8).reset_index(drop=True)


def _ventes(b: Base) -> pd.DataFrame:
    jx = {j[0]: j for j in JOURNAUX}
    x = b.pv[b.pv["DATE"] == b.t0].copy()
    x["type"] = x["JOURNAL"].map(lambda j: jx[j][2])
    x["credit"] = x["JOURNAL"].map(lambda j: jx[j][3])
    return x.groupby(["type", "credit"]).agg(n=("PIECE", "size"), derniere=("HEURE", "max")).reset_index()


def _devis(b: Base, now) -> pd.DataFrame:
    x = b.pv[b.pv["JOURNAL"] == "1Devi"].sort_values(["DATE", "PIECE"], ascending=False)
    nom = dict(zip(b.cli["C_ID"], b.cli["C_NOM"]))
    total = int((x["DATE"] >= b.t0 - timedelta(days=30)).sum())
    x = x.head(40)
    return pd.DataFrame({"journal": x["JOURNAL"], "piece": x["PIECE"], "date_doc": x["DATE"], "client": x["ID_CLI"].map(nom),
                         "age": (b.t0 - x["DATE"]).dt.days, "total": total}).reset_index(drop=True)


def _activite(b: Base, s) -> pd.DataFrame:
    jx = {j[0]: j for j in JOURNAUX}
    if "'V' AS sens" in s:
        x = b.pv[b.pv["DATE"] == b.t0]
        nom = dict(zip(b.cli["C_ID"], b.cli["C_NOM"]))
        return pd.DataFrame({"genre": "pi", "heure": x["HEURE"], "type": x["JOURNAL"].map(lambda j: jx[j][2]), "piece": x["PIECE"],
                             "sens": "V", "qui": x["ID_CLI"].map(lambda c: nom.get(c, ""))})
    if "'A' AS sens" in s:
        x = b.pa
        return pd.DataFrame({"genre": "pi", "heure": x["HEURE"], "type": 1, "piece": x["PIECE"], "sens": "A", "qui": ""})
    x = b.log[b.log["MOMENT"] >= b.t0]
    return pd.DataFrame({"genre": x["CONNEXION"].map(lambda c: "co" if c == "ON" else "de"), "heure": x["MOMENT"].dt.strftime("%H:%M"),
                         "type": None, "piece": None, "sens": None, "qui": x["NOM"]})


def _annul(b: Base, jours: int) -> pd.DataFrame:
    h = b.hc[b.hc["DATE"] >= b.t0 - timedelta(days=jours)]
    t = h[h["ANNULATION"] == 1].groupby(["JOURNAL", "PIECE"])["DATE"].max().reset_index(name="dernier")
    t = t.sort_values("dernier", ascending=False)
    n = len(t)
    t = t.head(40)
    x = h.merge(t, on=["JOURNAL", "PIECE"])
    existe = set(zip(b.pv["JOURNAL"], b.pv["PIECE"]))
    x = x.sort_values(["dernier", "JOURNAL", "PIECE", "DATE", "HEURE", "ORDRE"], ascending=[False, True, True, True, True, True])
    return pd.DataFrame({"journal": x["JOURNAL"], "piece": x["PIECE"], "date_p": x["DATE"], "heure": x["HEURE"], "montant": x["SOLDE"],
                         "mode": x["TYPE_PAIEM"], "mode_lib": x["TYPE_PAIEM"].map(MODES_PAIEM), "annule": x["ANNULATION"],
                         "utilisateur": x["ID_USER"].map(b._nom), "machine": x["MACHINE"], "dernier": x["dernier"], "n_tickets": n,
                         "ticket_absent": [0 if (j, p) in existe else 1 for j, p in zip(x["JOURNAL"], x["PIECE"])]}).reset_index(drop=True)


def _annul_users(b: Base, jours: int) -> pd.DataFrame:
    h = b.hc[b.hc["DATE"] >= b.t0 - timedelta(days=jours)].copy()
    h["utilisateur"] = h["ID_USER"].map(b._nom)
    g = h.groupby("utilisateur").apply(lambda d: pd.Series({
        "annulations": int((d["ANNULATION"] == 1).sum()), "montant": float(-d.loc[d["ANNULATION"] == 1, "SOLDE"].sum()),
        "paiements": len(d)}), include_groups=False).reset_index()
    g[["annulations", "paiements"]] = g[["annulations", "paiements"]].astype(int)
    g = g[g["annulations"] > 0].sort_values(["annulations", "montant"], ascending=False).head(12)
    return g.reset_index(drop=True)


def _prix_res(b: Base, jours: int) -> pd.DataFrame:
    x = b.prix[b.prix["date_p"] >= b.t0 - timedelta(days=jours)].copy()
    x = x[(x["sous_art"] == 1) | (x["sous_pra"] == 1) | (x["force_pu"] == 1)]
    x = x.sort_values(["date_p", "piece"], ascending=False).head(60)
    x["n_art"], x["n_pra"], x["n_force"] = int(x["sous_art"].sum()), int(x["sous_pra"].sum()), int(x["force_pu"].sum())
    x["perte"] = float(((x["pra"] - x["pu_net"]) * x["q"])[x["sous_pra"] == 1].sum())
    return x.reset_index(drop=True)


def _aud_periode(b: Base, s: str) -> tuple[datetime, datetime]:
    js = [int(v) for v in re.findall(r"DATEADD\(day, -(\d+), CAST\(GETDATE\(\) AS date\)\)", s)]
    debut = b.t0 - timedelta(days=min(js) if js else 6)
    avant = b.t0 - timedelta(days=max(js) if js else 13)
    return debut, avant


def _audit_agr(b: Base, s: str) -> pd.DataFrame:
    debut, avant = _aud_periode(b, s)
    a = b.aud
    p, pp = a[a["MOMENT"] >= debut], a[a["MOMENT"] >= avant]
    parts = [pd.DataFrame({"genre": "j", "k": [str(d) for d in pp.groupby(pp["MOMENT"].dt.date).size().index],
                           "x": None, "n": pp.groupby(pp["MOMENT"].dt.date).size().values}),
             pd.DataFrame({"genre": "h", "k": [str(h) for h in p.groupby(p["MOMENT"].dt.hour).size().index], "x": None,
                           "n": p.groupby(p["MOMENT"].dt.hour).size().values})]
    gu = p.groupby("USERNAME").size()
    parts.append(pd.DataFrame({"genre": "u", "k": gu.index, "x": None, "n": gu.values}))
    gt = p.groupby("TABLENAME").agg(n=("IDTY", "size"), x=("MOMENT", "max")).reset_index()
    parts.append(pd.DataFrame({"genre": "t", "k": gt["TABLENAME"], "x": gt["x"].dt.strftime("%Y-%m-%d %H:%M:%S"), "n": gt["n"]}))
    return pd.concat(parts, ignore_index=True)


def _audit_det(b: Base, s: str) -> pd.DataFrame:
    debut, _ = _aud_periode(b, s)
    a = b.aud[b.aud["MOMENT"] >= debut].sort_values(["MOMENT", "IDTY"], ascending=False)
    a = a.assign(rn=a.groupby("TABLENAME").cumcount() + 1)
    a = a[a["rn"] <= 200].sort_values(["TABLENAME", "MOMENT"], ascending=[True, False])
    return pd.DataFrame({"t": a["TABLENAME"], "rowid": a["ROWID"], "champ": a["COLNAME"], "action": a["ACTION"], "utilisateur": a["USERNAME"],
                         "avant": a["OLDVALUE"], "apres": a["NEWVALUE"], "quand": a["MOMENT"], "rn": a["rn"]}).reset_index(drop=True)


def _libelles(b: Base, t: str, params: dict) -> pd.DataFrame:
    vals = set(map(str, params.values()))
    src = {"CLI": (b.cli, "C_ID", lambda r: r["C_NOM"]), "STOCK": (b.stock, "S_ID", lambda r: r["S_MODELE"]),
           "USERS": (b.users, "ID", lambda r: r["NOM"]), "FOU": (b.fou, "F_ID", lambda r: r["F_NOM"]),
           "PIEDS_V": (b.pv, "ID", lambda r: f"{r['JOURNAL']} {r['PIECE']}")}.get(t)
    if not src:
        return pd.DataFrame(columns=["k", "l"])
    df, cle, f = src
    x = df[df[cle].astype(str).isin(vals)]
    return pd.DataFrame({"k": x[cle].astype(str), "l": [f(r) for _, r in x.iterrows()]})


# --------------------------------------------------------------------------- santé du serveur SQL (vues système)

TABLES_TAILLE = [("HISCAISS", 1_284_000, 412.0, 1), ("LIGNES_V", 2_950_000, 1260.0, 1), ("PIEDS_V", 486_000, 318.0, 1),
                 ("STOCK", 18_400, 46.0, 1), ("CLI", 9_870, 22.0, 1), ("AUDITING", 3_420_000, 1890.0, 0),
                 ("SESSIONS_LOG", 154_000, 31.0, 0), ("LIGNES_A", 210_000, 96.0, 1), ("PIEDS_A", 38_000, 24.0, 1),
                 ("JOURNAL_TMP", 74_000, 12.0, 0), ("USERS", 12, 0.1, 1), ("CTL", 1_480, 0.6, 1)]


def _sante(s: str, now: datetime) -> pd.DataFrame | None:
    if "SERVERPROPERTY('Edition')" in s:
        return pd.DataFrame({"edition": ["Standard Edition (64-bit)"], "moteur": [2], "version": ["16.0.4135.4"],
                             "base": ["MERCATOR_DEMO"], "checkdb": [now - timedelta(days=11, hours=3)]})
    if "recovery_model_desc" in s:
        return pd.DataFrame({"recuperation": ["FULL"], "auto_shrink": [0], "auto_close": [0], "verif_pages": ["CHECKSUM"], "compat": [160]})
    if "FILEPROPERTY" in s:
        return pd.DataFrame({"fid": [1, 2], "fichier": ["MERCATOR_DEMO", "MERCATOR_DEMO_log"], "genre": ["ROWS", "LOG"],
                             "chemin": [r"D:\SQLData\MERCATOR_DEMO.mdf", r"E:\SQLLog\MERCATOR_DEMO_log.ldf"], "mo": [6240.0, 2048.0],
                             "utilise": [5310.0, 1720.0], "max_pages": [-1, 268435456], "croissance": [8192, 10], "en_pourcent": [0, 1]})
    if "dm_os_volume_stats" in s:
        return pd.DataFrame({"volume": ["D:\\", "E:\\"], "total": [512000.0, 128000.0], "libre": [201000.0, 31500.0]})
    if "backupset" in s:
        rows = []
        for d in range(0, 30):
            fin = (now - timedelta(days=d)).replace(hour=23, minute=12, second=0)
            if fin > now:
                continue
            rows.append({"genre": "D", "fin": fin, "mo": 5050.0 - d * 9, "destination": r"\\NAS\Sauvegardes\MERCATOR_DEMO_FULL.bak"})
            for h in (10, 13, 16):
                f2 = fin.replace(hour=h, minute=0)
                if f2 <= now:
                    rows.append({"genre": "L", "fin": f2, "mo": 64.0, "destination": r"\\NAS\Sauvegardes\MERCATOR_DEMO_LOG.trn"})
        return pd.DataFrame(rows).sort_values("fin", ascending=False).reset_index(drop=True)
    if "sysjobs" in s:
        j = int((now - timedelta(days=1)).strftime("%Y%m%d"))
        return pd.DataFrame({"tache": ["Sauvegarde complète", "Sauvegarde du journal", "Reconstruction des index", "Mise à jour des statistiques"],
                             "active": [1, 1, 1, 1], "resultat": [1, 1, 0, 1], "jour": [j, j, j, j], "heure": [231200, 160000, 30000, 40000]})
    if "dm_db_stats_properties" in s:
        return pd.DataFrame({"tbl": ["AUDITING", "HISCAISS", "LIGNES_V"], "stat": ["PK_AUDITING", "IX_HISCAISS_DATE", "IX_LIGNES_V_PIECE"],
                             "maj": [now - timedelta(days=24), now - timedelta(days=9), now - timedelta(days=6)],
                             "lignes": [3_420_000, 1_284_000, 2_950_000], "modifs": [1_120_000, 402_000, 640_000]})
    if "TableHasPrimaryKey" in s:
        return pd.DataFrame([{"tbl": t, "lignes": l, "mo": m, "cle": c} for t, l, m, c in TABLES_TAILLE])
    if "dm_db_missing_index_details" in s:
        return pd.DataFrame({"tbl": ["HISCAISS", "AUDITING", "LIGNES_V"], "egal": ["[JOURNAL], [PIECE]", "[TABLENAME]", None],
                             "ineg": ["[DATE]", "[MOMENT]", "[DATE_MODIF]"], "incl": ["[SOLDE], [ANNULATION]", None, "[PU]"],
                             "util": [2480, 960, 74], "gain": [91.4, 78.2, 35.0], "score": [18400.0, 6100.0, 210.0]})
    if "AS ecritures" in s:
        return pd.DataFrame({"tbl": ["LIGNES_V", "STOCK"], "ix": ["IX_LIGNES_V_ANCIEN", "IX_STOCK_TMP"], "ecritures": [184_000, 9_200]})
    if "key_ordinal AS rang" in s:
        return pd.DataFrame({"tbl": ["CLI", "CLI", "PIEDS_V", "PIEDS_V"], "ix": ["IX_CLI_NOM", "IX_CLI_NOM2", "IX_PV_JP", "PK_PIEDS_V"],
                             "rang": [1, 1, 1, 1], "col": ["C_NOM", "C_NOM", "JOURNAL", "ID"]})
    if "max server memory" in s:
        return pd.DataFrame({"mo": [2147483647]})
    if "sqlserver_start_time" in s:
        return pd.DataFrame({"depart": [now - timedelta(days=17, hours=5)]})
    if "suspect_pages" in s:
        return pd.DataFrame({"n": [0]})
    if "blocking_session_id" in s:
        return pd.DataFrame({"spid": [], "par": [], "secondes": [], "poste": [], "compte": [], "attente": []})
    return None
