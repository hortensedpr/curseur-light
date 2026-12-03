"""Serveur web local : l'interface de Curseur dans le navigateur.

Sécurité (voir aussi SECURITE.md) :

- **écoute sur 127.0.0.1 uniquement** : l'app n'est pas joignable depuis le réseau ;
- **jeton de session** aléatoire, exigé sur chaque appel ``/api`` : une page
  web malveillante ouverte dans le même navigateur ne peut pas piloter l'app
  (protection CSRF) ;
- **contrôle de l'en-tête Host** : bloque les attaques par « DNS rebinding » ;
- **en-têtes stricts** : Content-Security-Policy sans script externe ni
  inline, pas d'intégration en iframe, pas de référent ;
- **taille des requêtes limitée** (20 Mo) et erreurs génériques côté client.

Le routage (classe ``Application``) est séparé du HTTP pour être testé sans réseau.
"""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
import urllib.parse
from datetime import date
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Optional

import hashlib

from . import (__version__, alertes, apprentissage, canaux, connecteurs, demande, demo, imports, marche, promotions,
               rapports, tarification)
from .base import Base
from .integrations import etiquettes

WEB = Path(__file__).parent / "web"
TAILLE_MAX = 20 * 1024 * 1024
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}


class ErreurClient(Exception):
    """Erreur due à la requête (400) : son message est montré à l'utilisateur."""


def avec_langue(html: bytes) -> bytes:
    """Ajoute le traducteur aux pages imprimables (rapport, fiche d'étiquettes) : il ne fait
    rien en français, et passe la page en anglais si l'utilisateur a choisi l'anglais."""
    return html.replace(b"</body>", b'<script src="/langue.js"></script>\n</body>', 1) if b"</body>" in html else html


class Application:
    def __init__(self, base: Base, dossier_rapports: Path, boutique: str = "Ma boutique",
                 aujourd_hui: Callable[[], str] = lambda: date.today().isoformat(), langue: str = "fr") -> None:
        self.base = base
        self.dossier_rapports = Path(dossier_rapports)
        self.dossier_rapports.mkdir(parents=True, exist_ok=True)
        self.boutique = boutique
        self.aujourd_hui = aujourd_hui
        self.langue = langue if langue in ("fr", "en") else "fr"
        self.verrou = threading.RLock()
        self._precision: Optional[tuple[str, Optional[dict]]] = None
        self.routes: list[tuple[str, re.Pattern, Callable]] = []
        for methode, motif, fonction in [
            ("GET", r"/api/accueil", self.accueil),
            ("GET", r"/api/produits", self.produits),
            ("GET", r"/api/produits/(?P<sku>[^/]+)", self.produit),
            ("POST", r"/api/produits/(?P<sku>[^/]+)/prix", self.fixer_prix),
            ("POST", r"/api/produits/(?P<sku>[^/]+)/reglages", self.reglages_produit),
            ("POST", r"/api/appliquer", self.appliquer),
            ("GET", r"/api/alertes", self.liste_alertes),
            ("POST", r"/api/alertes/verifier", self.verifier_alertes),
            ("POST", r"/api/alertes/(?P<id>\d+)/lue", self.alerte_lue),
            ("POST", r"/api/promo/simuler", self.simuler_promo),
            ("GET", r"/api/parametres", self.lire_parametres),
            ("POST", r"/api/parametres", self.ecrire_parametres),
            ("POST", r"/api/import", self.importer),
            ("GET", r"/api/export", self.exporter),
            ("GET", r"/api/rapports", self.liste_rapports),
            ("POST", r"/api/rapports", self.creer_rapport),
            ("GET", r"/api/sources", self.liste_sources),
            ("POST", r"/api/sources", self.ajouter_source),
            ("POST", r"/api/sources/(?P<id>\d+)/supprimer", self.supprimer_source),
            ("POST", r"/api/collecter", self.collecter),
            ("POST", r"/api/retours", self.ajouter_retour),
            ("GET", r"/api/retours", self.liste_retours),
            ("POST", r"/api/demo", self.charger_demo),
            ("POST", r"/api/donnees/supprimer", self.tout_supprimer),
            ("GET", r"/api/canaux", self.liste_canaux),
            ("POST", r"/api/canaux", self.ajouter_canal),
            ("POST", r"/api/canaux/(?P<code>[a-z0-9-]+)/desactiver", self.desactiver_canal),
            ("GET", r"/api/canaux/(?P<code>[a-z0-9-]+)/etiquettes", self.liste_etiquettes),
            ("GET", r"/api/canaux/(?P<code>[a-z0-9-]+)/etiquettes\.csv", self.fichier_etiquettes),
            ("GET", r"/api/modele/precision", self.precision_modele),
            ("GET", r"/api/integration/cles", self.liste_cles),
            ("POST", r"/api/integration/cles", self.creer_cle),
            ("POST", r"/api/integration/cles/(?P<id>\d+)/supprimer", self.supprimer_cle),
            # API d'intégration (clé dédiée, voir creer_serveur)
            ("POST", r"/api/v1/ventes", self.v1_ventes),
            ("POST", r"/api/v1/stocks", self.v1_stocks),
            ("GET", r"/api/v1/prix", self.v1_prix),
            ("GET", r"/api/v1/recommandations", self.v1_recommandations),
        ]:
            self.routes.append((methode, re.compile(motif + r"$"), fonction))

    # --- Routage ------------------------------------------------------------
    def traiter(self, methode: str, chemin: str, requete: Optional[dict] = None,
                query: Optional[dict] = None) -> tuple[int, str, bytes, dict]:
        for m, motif, fonction in self.routes:
            correspondance = motif.match(chemin)
            if m == methode and correspondance:
                arguments = {k: urllib.parse.unquote(v) for k, v in correspondance.groupdict().items()}
                try:
                    with self.verrou:
                        resultat = fonction(requete or {}, query or {}, **arguments)
                except (ErreurClient, ValueError) as e:
                    return 400, "application/json", _json({"erreur": str(e)}), {}
                if isinstance(resultat, tuple):  # (type, contenu, en-têtes) : fichier à télécharger
                    type_, contenu, entetes = resultat
                    return 200, type_, contenu, entetes
                return 200, "application/json", _json(resultat), {}
        return 404, "application/json", _json({"erreur": "Page inconnue."}), {}

    # --- Pages ------------------------------------------------------------
    def accueil(self, requete, query):
        jour = self.aujourd_hui()
        vide = not self.base.produits()
        if vide:
            return {"vide": True, "boutique": self.boutique, "version": __version__}
        r = rapports.construire(self.base, jour, precision=False)
        recos = sorted((x for x in tarification.recommander_tout(self.base, jour) if x.changement),
                       key=lambda x: -(x.gain_estime_jour or 0))
        return {
            "vide": False, "boutique": self.boutique, "date": jour, "version": __version__,
            "ca": r.ca, "ca_avant": r.ca_avant, "unites": r.unites, "unites_avant": r.unites_avant,
            "marge": r.marge, "marge_avant": r.marge_avant,
            "nb_produits": len(self.base.produits()),
            "alertes": alertes.liste(self.base, non_lues_seulement=True, limite=6),
            "nb_alertes": len(alertes.liste(self.base, non_lues_seulement=True)),
            "opportunites": [x.en_dict() for x in recos[:5]],
            "nb_recommandations": len(recos), "gain_potentiel_semaine": round(r.gain_potentiel_jour * 7, 2),
            "positions": r.positions, "jours": r.jours,
            "mode_auto": self.base.parametres().mode_auto,
            "par_canal": r.par_canal,
        }

    def produits(self, requete, query):
        jour = self.aujourd_hui()
        params = self.base.parametres()
        canal = query.get("canal", "web")
        canaux.canal(self.base, canal)
        sortie = []
        for p in self.base.produits():
            reco = tarification.recommander(self.base, p["sku"], jour, params, canal)
            m = marche.analyser(self.base, p["sku"], jour)
            sortie.append({**p, "prix": reco.prix_actuel, "reco": reco.en_dict(), "marche": {
                "min": m.minimum, "mediane": m.mediane, "max": m.maximum,
                "nb": m.nb_concurrents, "position": m.position}})
        return sortie

    def produit(self, requete, query, sku):
        jour = self.aujourd_hui()
        p = self._produit(sku)
        params = self.base.parametres()
        dem = demande.analyser(self.base, sku, jour, params.elasticite_defaut)
        m = marche.analyser(self.base, sku, jour)
        debut = (date.fromisoformat(jour).toordinal() - 89)
        debut_iso = date.fromordinal(debut).isoformat()
        return {
            "produit": p,
            "reco": tarification.recommander(self.base, sku, jour, params).en_dict(),
            "marche": {"prix": m.prix, "min": m.minimum, "mediane": m.mediane, "max": m.maximum,
                       "fourchette": m.fourchette, "position": m.position},
            "demande": {"moyenne_jour_28j": dem.moyenne_jour_28j, "moyenne_jour_7j": dem.moyenne_jour_7j,
                        "velocite": dem.velocite, "tendance": dem.tendance, "couverture_jours": dem.couverture_jours,
                        "saisonnalite": dem.saisonnalite, "elasticite": dem.elasticite.valeur,
                        "source_elasticite": dem.elasticite.source, "elasticite_en_clair": dem.elasticite.en_clair},
            "ventes": self.base.lignes(
                "SELECT date, SUM(quantite) AS quantite, MAX(promo) AS promo, "
                "SUM(quantite * prix_unitaire) / SUM(quantite) AS prix FROM ventes "
                "WHERE sku = ? AND date >= ? GROUP BY date ORDER BY date", sku, debut_iso),
            "concurrents": self.base.lignes(
                "SELECT concurrent, prix, date FROM prix_concurrents WHERE sku = ? AND date >= ? ORDER BY date",
                sku, debut_iso),
            "historique": self.base.lignes("SELECT * FROM historique_prix WHERE sku = ? ORDER BY date DESC LIMIT 20", sku),
            "canaux": [{**r.en_dict(), "ventes_jour_28j": demande.unites_par_jour(
                            self.base, sku, date.fromordinal(date.fromisoformat(jour).toordinal() - 27).isoformat(), jour, r.canal),
                        "prix_reference_30j": canaux.prix_reference_30j(self.base, sku, r.canal, jour)}
                       for r in tarification.recommander_canaux(self.base, sku, jour)],
            "promo_passees": effet.__dict__ if (effet := promotions.mesurer_promos_passees(self.base, sku)) else None,
        }

    def fixer_prix(self, requete, query, sku):
        self._produit(sku)
        prix = _positif(requete.get("prix"), "prix")
        canaux.fixer_prix(self.base, sku, str(requete.get("canal", "web")), round(prix, 2), self.aujourd_hui(),
                          "modification manuelle")
        return {"ok": True}

    def reglages_produit(self, requete, query, sku):
        self._produit(sku)
        valeurs = {}
        for champ in ("cout", "prix_min", "prix_max", "stock"):
            if champ in requete:
                v = requete[champ]
                valeurs[champ] = None if v in (None, "") else _positif(v, champ, zero_ok=(champ == "stock"))
        if valeurs.get("prix_min") and valeurs.get("prix_max") and valeurs["prix_min"] > valeurs["prix_max"]:
            raise ErreurClient("Le prix minimum doit être inférieur au prix maximum.")
        with self.base.transaction() as cx:
            for champ, v in valeurs.items():  # noms de colonnes issus de la liste fixe ci-dessus
                cx.execute(f"UPDATE produits SET {champ} = ? WHERE sku = ?", (v, sku))
        return {"ok": True}

    def appliquer(self, requete, query):
        jour = self.aujourd_hui()
        skus = requete.get("skus")
        canal = str(requete.get("canal", "web"))
        canaux.canal(self.base, canal)
        if not isinstance(skus, list) or not skus:
            raise ErreurClient("Sélectionnez au moins un produit.")
        appliques = 0
        for sku in skus:
            self._produit(str(sku))
            reco = tarification.recommander(self.base, str(sku), jour, canal=canal)
            if tarification.appliquer(self.base, reco, jour):
                appliques += 1
        return {"appliques": appliques}

    def liste_alertes(self, requete, query):
        return alertes.liste(self.base, non_lues_seulement=query.get("non_lues") == "1")

    def verifier_alertes(self, requete, query):
        return {"nouvelles": alertes.detecter(self.base, self.aujourd_hui())}

    def alerte_lue(self, requete, query, id):
        alertes.marquer_lue(self.base, int(id))
        return {"ok": True}

    def simuler_promo(self, requete, query):
        sku = str(requete.get("sku", ""))
        self._produit(sku)
        jour = self.aujourd_hui()
        canal = str(requete.get("canal", "web"))
        canaux.canal(self.base, canal)
        sim = promotions.simuler(self.base, sku, float(requete.get("remise", 0)), int(requete.get("duree", 7)), jour, canal)
        meilleure = promotions.meilleure_remise(self.base, sku, int(requete.get("duree", 7)), jour, canal)
        return {"simulation": sim.__dict__, "meilleure": meilleure.__dict__ if meilleure else None}

    def lire_parametres(self, requete, query):
        return self.base.parametres().__dict__

    def ecrire_parametres(self, requete, query):
        return self.base.enregistrer_parametres(requete).__dict__

    def importer(self, requete, query):
        type_, contenu = requete.get("type"), requete.get("contenu")
        if not isinstance(contenu, str) or not contenu.strip():
            raise ErreurClient("Le fichier est vide.")
        fonctions = {"produits": imports.importer_produits, "ventes": imports.importer_ventes,
                     "concurrents": imports.importer_concurrents}
        if type_ not in fonctions:
            raise ErreurClient("Type d'import inconnu.")
        bilan = fonctions[type_](self.base, contenu)
        return {"resume": bilan.resume(), "erreurs": bilan.erreurs[:20], "nb_erreurs": len(bilan.erreurs)}

    def exporter(self, requete, query):
        format_ = query.get("format", "csv")
        contenu = imports.exporter_prix(self.base, format_).encode("utf-8-sig")
        nom = f"curseur-prix-{format_}-{self.aujourd_hui()}.csv"
        return "text/csv; charset=utf-8", contenu, {"Content-Disposition": f'attachment; filename="{nom}"'}

    def liste_rapports(self, requete, query):
        return [{"fichier": f.name} for f in sorted(self.dossier_rapports.glob("rapport-*.html"), reverse=True)]

    def creer_rapport(self, requete, query):
        jour = self.aujourd_hui()
        if not self.base.produits():
            raise ErreurClient("Importez d'abord vos produits et vos ventes.")
        html = rapports.en_html(rapports.construire(self.base, jour), self.boutique)
        nom = f"rapport-{jour}.html"
        (self.dossier_rapports / nom).write_text(html, encoding="utf-8")
        return {"fichier": nom}

    def rapport(self, nom: str) -> Optional[bytes]:
        if not re.fullmatch(r"rapport-\d{4}-\d{2}-\d{2}\.html", nom):  # pas de « ../ » possible
            return None
        chemin = self.dossier_rapports / nom
        return chemin.read_bytes() if chemin.exists() else None

    def liste_sources(self, requete, query):
        return [{**s, "config": json.loads(s["config"])} for s in self.base.lignes("SELECT * FROM sources ORDER BY id")]

    def ajouter_source(self, requete, query):
        config = requete.get("config")
        if not isinstance(config, dict):
            raise ErreurClient("Configuration invalide.")
        return {"id": connecteurs.ajouter_source(self.base, str(requete.get("type")), str(requete.get("nom") or config.get("concurrent", "")), config)}

    def supprimer_source(self, requete, query, id):
        connecteurs.supprimer_source(self.base, int(id))
        return {"ok": True}

    def collecter(self, requete, query):
        bilan = connecteurs.collecter(self.base, self.aujourd_hui())
        return {"trouves": bilan.trouves, "erreurs": bilan.erreurs}

    def ajouter_retour(self, requete, query):
        note = requete.get("note")
        if note is not None and note not in (1, 2, 3, 4, 5):
            raise ErreurClient("La note va de 1 à 5.")
        commentaire = str(requete.get("commentaire", ""))[:4000]
        with self.base.transaction() as cx:
            cx.execute("INSERT INTO retours (date, page, note, commentaire) VALUES (?, ?, ?, ?)",
                       (self.aujourd_hui(), str(requete.get("page", ""))[:50], note, commentaire))
        return {"ok": True}

    def liste_retours(self, requete, query):
        return self.base.lignes("SELECT * FROM retours ORDER BY id DESC")

    def charger_demo(self, requete, query):
        if self.base.produits(actifs_seulement=False):
            raise ErreurClient("La démo ne se charge que dans une boutique vide.")
        langue = (query.get("langue") if isinstance(query, dict) else None) or self.langue
        langue = langue if langue in ("fr", "en") else "fr"
        demo.charger(self.base, self.aujourd_hui(), langue=langue)
        alertes.detecter(self.base, self.aujourd_hui())
        self.boutique = demo.BOUTIQUE_DEMO[langue]
        return {"ok": True}

    def tout_supprimer(self, requete, query):
        if requete.get("confirmation") != "SUPPRIMER":
            raise ErreurClient("Tapez SUPPRIMER pour confirmer.")
        self.base.tout_supprimer()
        for f in self.dossier_rapports.glob("rapport-*.html"):
            f.unlink()
        return {"ok": True}

    # --- Canaux et étiquettes --------------------------------------------
    def liste_canaux(self, requete, query):
        jour = self.aujourd_hui()
        debut = date.fromordinal(date.fromisoformat(jour).toordinal() - 6).isoformat()
        sortie = []
        for c in canaux.liste(self.base, actifs_seulement=False):
            ca = self.base.ligne("SELECT COALESCE(SUM(quantite * prix_unitaire), 0) AS ca FROM ventes "
                                 "WHERE canal = ? AND date BETWEEN ? AND ?", c["code"], debut, jour)["ca"]
            sortie.append({**c, "ca_7j": ca})
        return sortie

    def ajouter_canal(self, requete, query):
        canaux.ajouter(self.base, str(requete.get("code", "")), str(requete.get("nom", "")),
                       str(requete.get("type", "magasin")), str(requete.get("zone", "")),
                       int(requete.get("frequence_etiquettes", 7) or 0))
        return {"ok": True}

    def desactiver_canal(self, requete, query, code):
        canaux.desactiver(self.base, code)
        return {"ok": True}

    def liste_etiquettes(self, requete, query, code):
        canaux.canal(self.base, code)
        depuis = query.get("depuis") or date.fromordinal(date.fromisoformat(self.aujourd_hui()).toordinal() - 7).isoformat()
        return etiquettes.changements(self.base, code, depuis)

    def fichier_etiquettes(self, requete, query, code):
        canaux.canal(self.base, code)
        contenu = etiquettes.fichier_etiquettes_electroniques(self.base, code).encode("utf-8-sig")
        nom = f"etiquettes-{code}-{self.aujourd_hui()}.csv"
        return "text/csv; charset=utf-8", contenu, {"Content-Disposition": f'attachment; filename="{nom}"'}

    def fiche_etiquettes(self, code: str, depuis: Optional[str]) -> Optional[bytes]:
        if not re.fullmatch(r"[a-z0-9-]{1,40}", code) or (depuis and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", depuis)):
            return None
        jour = self.aujourd_hui()
        depuis = depuis or date.fromordinal(date.fromisoformat(jour).toordinal() - 7).isoformat()
        with self.verrou:
            try:
                return etiquettes.fiche_html(self.base, code, depuis, jour).encode("utf-8")
            except ValueError:
                return None

    def precision_modele(self, requete, query):
        """Précision des prévisions, mesurée sur des jours jamais vus (calculée une fois par jour)."""
        jour = self.aujourd_hui()
        if not self._precision or self._precision[0] != jour:
            e = apprentissage.evaluer_tout(self.base, jour)
            self._precision = (jour, None if e is None else {**e.__dict__, "gain": round(e.gain, 3)})
        return self._precision[1] or {}

    # --- Clés d'intégration ------------------------------------------------
    def liste_cles(self, requete, query):
        return self.base.lignes("SELECT id, nom, creee FROM cles_integration ORDER BY id")

    def creer_cle(self, requete, query):
        nom = str(requete.get("nom", "")).strip()[:60]
        if not nom:
            raise ErreurClient("Donnez un nom à la clé (ex. « Caisse centrale »).")
        cle = "cur_" + secrets.token_urlsafe(32)
        with self.base.transaction() as cx:
            cx.execute("INSERT INTO cles_integration (nom, empreinte, creee) VALUES (?, ?, ?)",
                       (nom, _empreinte(cle), self.aujourd_hui()))
        return {"cle": cle, "avertissement": "Copiez cette clé maintenant : elle ne sera plus jamais affichée."}

    def supprimer_cle(self, requete, query, id):
        with self.base.transaction() as cx:
            cx.execute("DELETE FROM cles_integration WHERE id = ?", (int(id),))
        return {"ok": True}

    def cle_valide(self, cle: str) -> bool:
        if not cle.startswith("cur_"):
            return False
        with self.verrou:
            return self.base.ligne("SELECT 1 AS ok FROM cles_integration WHERE empreinte = ?", _empreinte(cle)) is not None

    # --- API d'intégration v1 ---------------------------------------------
    def v1_ventes(self, requete, query):
        """Reçoit des ventes : {"ventes": [{"sku", "date", "quantite", "prix_unitaire", "canal"?, "promo"?}]}."""
        ventes = requete.get("ventes")
        if not isinstance(ventes, list) or len(ventes) > 50_000:
            raise ErreurClient("Attendu : {\"ventes\": [...]} (50 000 lignes au plus par appel).")
        connus = {c["code"] for c in canaux.liste(self.base, actifs_seulement=False)}
        acceptees, refus = 0, []
        with self.base.transaction() as cx:
            for i, v in enumerate(ventes):
                try:
                    canal = str(v.get("canal", "web"))
                    if canal not in connus:
                        raise ValueError(f"canal inconnu « {canal} »")
                    jour = str(v["date"])[:10]
                    date.fromisoformat(jour)
                    quantite, prix = int(v["quantite"]), float(v["prix_unitaire"])
                    if quantite <= 0 or prix <= 0:
                        raise ValueError("quantité et prix doivent être positifs")
                    cx.execute("""INSERT INTO ventes (sku, date, quantite, prix_unitaire, promo, canal) VALUES (?, ?, ?, ?, ?, ?)
                                  ON CONFLICT(sku, date, prix_unitaire, promo, canal) DO UPDATE SET quantite = excluded.quantite""",
                               (str(v["sku"]), jour, quantite, round(prix, 2), int(bool(v.get("promo"))), canal))
                    acceptees += 1
                except (KeyError, TypeError, ValueError) as e:
                    refus.append(f"ligne {i} : {e}")
        return {"acceptees": acceptees, "refusees": len(refus), "erreurs": refus[:50]}

    def v1_stocks(self, requete, query):
        """Met à jour les stocks : {"stocks": [{"sku", "stock"}]}."""
        stocks = requete.get("stocks")
        if not isinstance(stocks, list):
            raise ErreurClient("Attendu : {\"stocks\": [...]}.")
        maj = 0
        with self.base.transaction() as cx:
            for s_ in stocks:
                try:
                    maj += cx.execute("UPDATE produits SET stock = ? WHERE sku = ?",
                                      (max(0, int(s_["stock"])), str(s_["sku"]))).rowcount
                except (KeyError, TypeError, ValueError):
                    continue
        return {"mis_a_jour": maj}

    def v1_prix(self, requete, query):
        canal = query.get("canal", "web")
        canaux.canal(self.base, canal)
        return {"canal": canal, "prix": {p["sku"]: canaux.prix(self.base, p["sku"], canal) for p in self.base.produits()}}

    def v1_recommandations(self, requete, query):
        canal = query.get("canal", "web")
        recos = tarification.recommander_tout(self.base, self.aujourd_hui(), canal)
        return {"canal": canal, "recommandations": [
            {"sku": r.sku, "prix_actuel": r.prix_actuel, "prix_recommande": r.prix_recommande,
             "confiance": r.confiance, "raisons": r.raisons} for r in recos if r.changement]}

    # --- Outils -----------------------------------------------------------
    def _produit(self, sku: str) -> dict:
        p = self.base.produit(sku)
        if p is None:
            raise ErreurClient(f"Produit inconnu : {sku}")
        return p

    # --- Tâche de fond ----------------------------------------------------
    def tache_periodique(self) -> dict:
        """Ce que l'app fait seule, toutes les 30 minutes : alertes, et prix si le mode automatique est actif."""
        jour = self.aujourd_hui()
        with self.verrou:
            nouvelles = alertes.detecter(self.base, jour)
            appliques = 0
            if self.base.parametres().mode_auto:
                for c in canaux.liste(self.base):  # site d'abord : les magasins s'alignent ensuite sur lui
                    for reco in tarification.recommander_tout(self.base, jour, c["code"]):
                        if reco.confiance != "faible" and tarification.appliquer(self.base, reco, jour, auto=True):
                            appliques += 1
        return {"alertes": len(nouvelles), "prix_appliques": appliques}


def _empreinte(cle: str) -> str:
    return hashlib.sha256(cle.encode()).hexdigest()


def _json(donnees) -> bytes:
    return json.dumps(donnees, ensure_ascii=False, default=str).encode("utf-8")


def _positif(valeur, nom: str, zero_ok: bool = False) -> float:
    try:
        v = float(str(valeur).replace(",", "."))
    except (TypeError, ValueError):
        raise ErreurClient(f"Valeur invalide pour {nom}.") from None
    if v < 0 or (v == 0 and not zero_ok):
        raise ErreurClient(f"{nom.capitalize()} doit être positif.")
    return v


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

ENTETES_SECURITE = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
                               "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def creer_serveur(app: Application, port: int = 8765, hote: str = "127.0.0.1",
                  noms_publics: tuple[str, ...] = ()) -> tuple[ThreadingHTTPServer, str]:
    """Serveur HTTP. Par défaut, il n'écoute que sur la machine locale.

    Pour un serveur d'entreprise (``hote="0.0.0.0"``), indiquez les noms
    d'hôte autorisés (``noms_publics``) et placez-le derrière un proxy HTTPS.
    """
    jeton = secrets.token_urlsafe(32)
    hotes = {f"127.0.0.1:{port}", f"localhost:{port}"} | set(noms_publics)

    class Gestionnaire(BaseHTTPRequestHandler):
        server_version = "Curseur"
        sys_version = ""

        def log_message(self, format, *args):  # pas de journal des requêtes (qui pourraient contenir des données)
            pass

        def _envoyer(self, code: int, type_: str, contenu: bytes, entetes: Optional[dict] = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", type_)
            self.send_header("Content-Length", str(len(contenu)))
            for k, v in {**ENTETES_SECURITE, **(entetes or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(contenu)

        def _refus(self, code: int, message: str) -> None:
            self._envoyer(code, "application/json", _json({"erreur": message}))

        def _traiter(self, methode: str) -> None:
            if self.headers.get("Host") not in hotes:
                return self._refus(403, "Hôte non autorisé.")
            url = urllib.parse.urlsplit(self.path)
            query = dict(urllib.parse.parse_qsl(url.query))
            chemin = url.path

            if chemin.startswith("/api/v1/"):
                autorisation = self.headers.get("Authorization", "")
                if not autorisation.startswith("Bearer ") or not app.cle_valide(autorisation[7:].strip()):
                    return self._refus(401, "Clé d'intégration manquante ou invalide.")
            elif chemin.startswith(("/api/", "/rapports/", "/etiquettes/")):
                fourni = self.headers.get("X-Curseur-Jeton") or query.get("jeton", "")
                if not secrets.compare_digest(fourni, jeton):
                    return self._refus(403, "Session expirée : rechargez la page.")
            if chemin.startswith("/etiquettes/") and chemin.endswith(".html"):
                contenu = app.fiche_etiquettes(chemin[len("/etiquettes/"):-5], query.get("depuis"))
                return self._envoyer(200, TYPES[".html"], avec_langue(contenu)) if contenu else self._refus(404, "Magasin introuvable.")
            if chemin.startswith("/rapports/"):
                contenu = app.rapport(chemin.split("/", 2)[2])
                # le rapport porte ses styles en ligne (page autonome et imprimable) : on les autorise pour cette page
                csp = ENTETES_SECURITE["Content-Security-Policy"].replace("style-src 'self'", "style-src 'self' 'unsafe-inline'")
                return (self._envoyer(200, TYPES[".html"], avec_langue(contenu), {"Content-Security-Policy": csp}) if contenu
                        else self._refus(404, "Rapport introuvable."))
            if chemin.startswith("/api/"):
                requete = None
                if methode == "POST":
                    taille = int(self.headers.get("Content-Length") or 0)
                    if taille > TAILLE_MAX:
                        return self._refus(413, "Fichier trop volumineux (20 Mo maximum).")
                    try:
                        requete = json.loads(self.rfile.read(taille) or b"{}")
                    except json.JSONDecodeError:
                        return self._refus(400, "Requête illisible.")
                    if not isinstance(requete, dict):
                        return self._refus(400, "Requête illisible.")
                try:
                    code, type_, contenu, entetes = app.traiter(methode, chemin, requete, query)
                except Exception:  # erreur interne : message générique, aucun détail technique exposé
                    return self._refus(500, "Une erreur inattendue est survenue. Réessayez ou rechargez la page.")
                return self._envoyer(code, type_, contenu, entetes)

            if methode != "GET":
                return self._refus(405, "Méthode non autorisée.")
            nom = "index.html" if chemin in ("/", "/index.html") else chemin.lstrip("/")
            fichier = (WEB / nom).resolve()
            if WEB.resolve() not in fichier.parents or not fichier.is_file() or fichier.suffix not in TYPES:
                return self._refus(404, "Page introuvable.")
            contenu = fichier.read_bytes()
            if nom == "index.html":
                contenu = contenu.replace(b"__JETON__", escape(jeton).encode()).replace(b"__LANGUE__", app.langue.encode())
            self._envoyer(200, TYPES[fichier.suffix], contenu)

        def do_GET(self):
            self._traiter("GET")

        def do_POST(self):
            self._traiter("POST")

    serveur = ThreadingHTTPServer((hote, port), Gestionnaire)
    serveur.daemon_threads = True
    return serveur, jeton


def demarrer_tache_de_fond(app: Application, intervalle: float = 1800) -> threading.Thread:
    def boucle():
        while True:
            try:
                app.tache_periodique()
            except Exception:
                pass  # une tâche de fond ne doit jamais arrêter l'app
            time.sleep(intervalle)

    fil = threading.Thread(target=boucle, daemon=True)
    fil.start()
    return fil
