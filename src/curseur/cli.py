"""Commandes de Curseur.

    curseur lancer               ouvre l'application dans le navigateur
    curseur lancer --demo        idem, avec la boutique de démonstration (données fictives)
    curseur quotidien            collecte des prix, alertes, prix automatiques : à programmer chaque jour
    curseur rapport              rapport hebdomadaire : à programmer chaque lundi
    curseur banc-essai           test de la stratégie sur un marché simulé, contre des prix fixes
    curseur woocommerce importer|publier   synchronisation avec une boutique WooCommerce

Les données sont rangées dans ~/.curseur (ou dans le dossier indiqué par
--donnees ou par la variable d'environnement CURSEUR_DONNEES).
"""

from __future__ import annotations

import argparse
import os
import sys
import webbrowser
from datetime import date
from pathlib import Path
from typing import Optional

from . import __version__, alertes, canaux, connecteurs, demo, rapports, simulation, tarification
from .base import Base
from .serveur import Application, creer_serveur, demarrer_tache_de_fond


def _dossier(args: argparse.Namespace) -> Path:
    dossier = Path(args.donnees or os.environ.get("CURSEUR_DONNEES") or Path.home() / ".curseur")
    if getattr(args, "demo", False):
        dossier = dossier / ("demo-en" if getattr(args, "langue", "fr") == "en" else "demo")
    dossier.mkdir(parents=True, exist_ok=True)
    dossier.chmod(0o700)  # dossier lisible par son seul propriétaire
    return dossier


def _cmd_lancer(args: argparse.Namespace) -> int:
    dossier = _dossier(args)
    base = Base(dossier / "curseur.sqlite")
    boutique = args.boutique
    if args.demo and not base.produits(actifs_seulement=False):
        demo.charger(base, date.today().isoformat(), langue=args.langue)
        boutique = demo.BOUTIQUE_DEMO[args.langue]
    app = Application(base, dossier / "rapports", boutique, langue=args.langue)
    serveur, jeton = creer_serveur(app, args.port, args.hote, tuple(args.nom_public or ()))
    demarrer_tache_de_fond(app)
    adresse = f"http://127.0.0.1:{args.port}/"
    if args.hote != "127.0.0.1":
        print("⚠ Curseur écoute sur le réseau : placez-le derrière un proxy HTTPS (voir docs/ARCHITECTURE.md).")
    print(f"Curseur {__version__} est lancé : {adresse}")
    print(f"Données : {dossier}")
    print("Laissez cette fenêtre ouverte. Ctrl+C pour arrêter.")
    if not args.sans_navigateur:
        webbrowser.open(adresse)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nCurseur est arrêté.")
    return 0


def _cmd_quotidien(args: argparse.Namespace) -> int:
    dossier = _dossier(args)
    base = Base(dossier / "curseur.sqlite")
    jour = date.today().isoformat()
    bilan = connecteurs.collecter(base, jour)
    print(f"Prix concurrents collectés : {bilan.trouves}" + (f" ({len(bilan.erreurs)} problème(s))" if bilan.erreurs else ""))
    for erreur in bilan.erreurs:
        print(f"  ⚠ {erreur}")
    nouvelles = alertes.detecter(base, jour)
    print(f"Nouvelles alertes : {len(nouvelles)}")
    for a in nouvelles:
        print(f"  [{a['gravite']}] {a['message']}")
    if base.parametres().mode_auto:
        appliques = 0
        for c in canaux.liste(base):  # site d'abord, puis magasins
            appliques += sum(tarification.appliquer(base, r, jour, auto=True)
                             for r in tarification.recommander_tout(base, jour, c["code"]) if r.confiance != "faible")
        print(f"Prix appliqués automatiquement : {appliques}")
    return 0


def _cmd_banc_essai(args: argparse.Namespace) -> int:
    print(f"Marché simulé, {args.semaines} semaines : Curseur contre des prix fixes (mêmes clients, même hasard)…\n")
    r = simulation.lancer(args.semaines)
    for bras in (r.curseur, r.temoin):
        print(f"  {bras.nom:<12} marge {bras.marge:>12,.0f} €   CA {bras.ca:>12,.0f} €   {bras.unites:>7} unités"
              .replace(",", " "))
    print(f"\n  Écart de marge : {r.gain_marge:+.1%} · {r.curseur.changements} changements de prix")
    for code, c in r.curseur.par_canal.items():
        t = r.temoin.par_canal.get(code, {}).get("marge") or 1
        print(f"    {code:<14} {c['marge'] / t - 1:+.1%}")
    print(f"\n  Garde-fous franchis : {len(r.violations)}")
    for v in r.violations[:20]:
        print(f"    ⚠ {v}")
    return 1 if r.violations else 0


def _cmd_woocommerce(args: argparse.Namespace) -> int:
    from .integrations.base import publier, synchroniser
    from .integrations.woocommerce import WooCommerce
    dossier = _dossier(args)
    base = Base(dossier / "curseur.sqlite")
    boutique = WooCommerce()
    if args.action == "importer":
        b = synchroniser(base, boutique, args.depuis or date.fromordinal(date.today().toordinal() - 180).isoformat())
        print(f"{b.produits} produit(s) et {b.ventes} ligne(s) de ventes importés depuis WooCommerce.")
    else:
        b = publier(base, boutique)
        print(f"{b.prix_publies} prix publiés sur WooCommerce.")
    for e in b.erreurs:
        print(f"  ⚠ {e}")
    return 1 if b.erreurs else 0


def _cmd_rapport(args: argparse.Namespace) -> int:
    dossier = _dossier(args)
    base = Base(dossier / "curseur.sqlite")
    jour = args.date or date.today().isoformat()
    sortie = dossier / "rapports" / f"rapport-{jour}.html"
    sortie.parent.mkdir(exist_ok=True)
    sortie.write_text(rapports.en_html(rapports.construire(base, jour), args.boutique), encoding="utf-8")
    print(f"Rapport : {sortie}")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parseur = argparse.ArgumentParser(prog="curseur", description="Pricing dynamique pour e-commerçants, en local.")
    parseur.add_argument("--version", action="version", version=f"curseur {__version__}")
    parseur.add_argument("--donnees", help="dossier des données (défaut : ~/.curseur)")
    parseur.add_argument("--boutique", default="Ma boutique", help="nom affiché de la boutique")
    sous = parseur.add_subparsers(dest="commande", required=True)

    p = sous.add_parser("lancer", help="ouvre l'application dans le navigateur")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--demo", action="store_true", help="boutique de démonstration (données fictives, dossier séparé)")
    p.add_argument("--sans-navigateur", action="store_true", help="ne pas ouvrir le navigateur")
    p.add_argument("--hote", default="127.0.0.1", help="adresse d'écoute (défaut : cette machine seulement)")
    p.add_argument("--nom-public", action="append", help="nom d'hôte autorisé derrière un proxy (ex. prix.enseigne.local)")
    p.add_argument("--langue", choices=("fr", "en"), default="fr",
                   help="langue de l'interface par défaut (modifiable ensuite dans l'application) ; en anglais, la démo l'est aussi")
    p.set_defaults(func=_cmd_lancer)

    p = sous.add_parser("banc-essai", help="teste la stratégie sur un marché simulé, contre des prix fixes")
    p.add_argument("--semaines", type=int, default=12)
    p.set_defaults(func=_cmd_banc_essai, demo=False)

    p = sous.add_parser("woocommerce", help="importe depuis / publie vers une boutique WooCommerce")
    p.add_argument("action", choices=["importer", "publier"])
    p.add_argument("--depuis", help="date de début des commandes à importer (AAAA-MM-JJ)")
    p.set_defaults(func=_cmd_woocommerce, demo=False)

    p = sous.add_parser("quotidien", help="collecte, alertes et prix automatiques (à programmer chaque jour)")
    p.set_defaults(func=_cmd_quotidien, demo=False)

    p = sous.add_parser("rapport", help="génère le rapport hebdomadaire")
    p.add_argument("--date", help="dernier jour couvert (AAAA-MM-JJ, défaut : aujourd'hui)")
    p.set_defaults(func=_cmd_rapport, demo=False)

    args = parseur.parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError) as e:
        print(f"curseur : {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
