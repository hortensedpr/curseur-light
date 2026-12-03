"""Rapport hebdomadaire : ce qui s'est passé, et quoi faire maintenant.

Le rapport couvre les 7 jours qui se terminent à la date choisie, comparés
aux 7 jours précédents. Il tient sur une page imprimable et se lit en deux
minutes, de haut en bas :

1. les chiffres clés (chiffre d'affaires, unités, marge) et leur évolution ;
2. les ventes jour par jour ;
3. les produits qui portent la semaine, et ceux qui reculent ;
4. les changements de prix et leur effet mesuré ;
5. la position face aux concurrents et les alertes ;
6. **trois actions concrètes** pour la semaine suivante.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from html import escape
from typing import Optional

from . import apprentissage, canaux
from . import demande as demande_mod
from . import marche as marche_mod
from . import promotions, tarification
from .base import Base
from .format import euros, pct
from .integrations import etiquettes


def _j(d: str, n: int) -> str:
    return (date.fromisoformat(d) + timedelta(days=n)).isoformat()


@dataclass
class Rapport:
    debut: str
    fin: str
    ca: float
    ca_avant: float
    unites: int
    unites_avant: int
    marge: Optional[float]
    marge_avant: Optional[float]
    part_promo: float
    jours: list[tuple[str, float]]
    top: list[dict]
    en_recul: list[dict]
    changements: list[dict]
    positions: dict[str, int]
    alertes: list[dict]
    gain_potentiel_jour: float
    nb_recommandations: int
    actions: list[str] = field(default_factory=list)
    par_canal: list[dict] = field(default_factory=list)
    precision: Optional[dict] = None


def _totaux(base: Base, debut: str, fin: str, canal: Optional[str] = None) -> tuple[float, int, Optional[float], float]:
    l = base.ligne(
        """SELECT COALESCE(SUM(v.quantite * v.prix_unitaire), 0) AS ca, COALESCE(SUM(v.quantite), 0) AS u,
                  SUM(CASE WHEN p.cout IS NULL THEN NULL ELSE v.quantite * (v.prix_unitaire - p.cout) END) AS m,
                  COALESCE(SUM(CASE WHEN v.promo = 1 THEN v.quantite * v.prix_unitaire END), 0) AS ca_promo
           FROM ventes v LEFT JOIN produits p ON p.sku = v.sku WHERE v.date BETWEEN ? AND ?
             AND (? IS NULL OR v.canal = ?)""",
        debut, fin, canal, canal,
    )
    return l["ca"], l["u"], l["m"], (l["ca_promo"] / l["ca"] if l["ca"] else 0.0)


def construire(base: Base, fin: str, precision: bool = True) -> Rapport:
    debut = _j(fin, -6)
    ca, u, m, part_promo = _totaux(base, debut, fin)
    ca_av, u_av, m_av, _ = _totaux(base, _j(fin, -13), _j(fin, -7))

    jours = [(r["date"], r["ca"]) for r in base.lignes(
        "SELECT date, SUM(quantite * prix_unitaire) AS ca FROM ventes WHERE date BETWEEN ? AND ? GROUP BY date ORDER BY date",
        _j(fin, -13), fin)]

    par_produit = base.lignes(
        """SELECT p.sku, p.nom,
                  COALESCE(SUM(CASE WHEN v.date BETWEEN ? AND ? THEN v.quantite * v.prix_unitaire END), 0) AS ca,
                  COALESCE(SUM(CASE WHEN v.date BETWEEN ? AND ? THEN v.quantite END), 0) AS u,
                  COALESCE(SUM(CASE WHEN v.date BETWEEN ? AND ? THEN v.quantite END), 0) AS u_avant
           FROM produits p LEFT JOIN ventes v ON v.sku = p.sku WHERE p.actif = 1 GROUP BY p.sku""",
        debut, fin, debut, fin, _j(fin, -13), _j(fin, -7),
    )
    top = sorted(par_produit, key=lambda r: -r["ca"])[:5]
    en_recul = sorted([r for r in par_produit if r["u_avant"] >= 5 and r["u"] < r["u_avant"]],
                      key=lambda r: r["u"] / r["u_avant"])[:5]

    changements = []
    for c in base.lignes("SELECT h.*, p.nom FROM historique_prix h JOIN produits p ON p.sku = h.sku "
                         "WHERE h.date BETWEEN ? AND ? ORDER BY h.date DESC", _j(fin, -27), fin):
        apres_jours = (date.fromisoformat(fin) - date.fromisoformat(c["date"])).days + 1
        avant = demande_mod.unites_par_jour(base, c["sku"], _j(c["date"], -14), _j(c["date"], -1))
        effet = None
        if apres_jours >= 7 and avant > 0:
            apres = demande_mod.unites_par_jour(base, c["sku"], c["date"], _j(c["date"], min(apres_jours, 14) - 1))
            effet = apres / avant - 1
        changements.append({**c, "effet_ventes": effet, "recul_jours": apres_jours})

    positions = {"moins cher que le marché": 0, "dans le marché": 0, "plus cher que le marché": 0, "pas de données": 0}
    for p in base.produits():
        positions[marche_mod.analyser(base, p["sku"], fin).position] += 1

    alertes = base.lignes("SELECT * FROM alertes WHERE date BETWEEN ? AND ? ORDER BY "
                          "CASE gravite WHEN 'urgent' THEN 0 WHEN 'attention' THEN 1 ELSE 2 END, date DESC", debut, fin)
    recos = [r for r in tarification.recommander_tout(base, fin) if r.changement]
    gain = sum(r.gain_estime_jour or 0 for r in recos if (r.gain_estime_jour or 0) > 0)

    rapport = Rapport(debut, fin, ca, ca_av, u, u_av, m, m_av, part_promo, jours, top, en_recul,
                      changements, positions, alertes, round(gain, 2), len(recos))
    for c in canaux.liste(base):
        c_ca, c_u, c_m, _ = _totaux(base, debut, fin, c["code"])
        c_ca_av, _, _, _ = _totaux(base, _j(fin, -13), _j(fin, -7), c["code"])
        rapport.par_canal.append({
            "code": c["code"], "nom": c["nom"], "type": c["type"], "ca": c_ca, "ca_avant": c_ca_av,
            "unites": c_u, "marge": c_m,
            "etiquettes": len(etiquettes.changements(base, c["code"], debut)) if c["type"] == "magasin" else None,
        })
    if precision:
        e = apprentissage.evaluer_tout(base, fin)
        rapport.precision = {**e.__dict__, "gain": e.gain} if e else None
    rapport.actions = _actions(base, rapport, recos, fin)
    return rapport


def _actions(base: Base, r: Rapport, recos, fin: str) -> list[str]:
    actions = []
    urgentes = [a for a in r.alertes if a["gravite"] == "urgent"]
    if urgentes:
        actions.append(f"Traiter {len(urgentes)} alerte(s) urgente(s), en commençant par : {urgentes[0]['message']}")
    if recos:
        actions.append(f"Examiner {len(recos)} recommandation(s) de prix : gain de marge estimé "
                       f"{euros(r.gain_potentiel_jour * 7)} par semaine si elles sont appliquées.")
    params = base.parametres()
    for p in base.produits():
        dem = demande_mod.analyser(base, p["sku"], fin, params.elasticite_defaut)
        if dem.couverture_jours and dem.couverture_jours > params.jours_couverture_surstock:
            sim = promotions.meilleure_remise(base, p["sku"], 7, fin)
            if sim:
                actions.append(f"Surstock sur « {p['nom']} » ({dem.couverture_jours:.0f} jours de ventes) : "
                               f"une remise de {sim.remise:.0f} % pendant 7 jours resterait rentable ({sim.explication})")
            else:
                actions.append(f"Surstock sur « {p['nom']} » ({dem.couverture_jours:.0f} jours de ventes) : "
                               "aucune remise simple n'est rentable, envisagez un lot ou un cadeau.")
            break
    if not actions:
        actions.append("Rien d'urgent : gardez le cap et vérifiez les prix concurrents en milieu de semaine.")
    return actions[:3]


# --------------------------------------------------------------------------
# Mise en page HTML
# --------------------------------------------------------------------------

def _evolution(actuel: Optional[float], avant: Optional[float]) -> str:
    if actuel is None or not avant:
        return ""
    v = actuel / avant - 1
    classe = "plus" if v >= 0 else "moins"
    return f'<span class="{classe}">{pct(v, signe=True)} vs semaine précédente</span>'


def _date_fr(d: str) -> str:
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
            "septembre", "octobre", "novembre", "décembre"]
    x = date.fromisoformat(d)
    return f"{x.day} {mois[x.month - 1]} {x.year}"


def en_html(r: Rapport, boutique: str = "Ma boutique") -> str:
    e = escape
    taux_marge = f"{pct(r.marge / r.ca)} du CA" if r.marge is not None and r.ca else ""
    barres = ""
    if r.jours:
        maxi = max(v for _, v in r.jours) or 1
        n = len(r.jours)
        largeur = 640 / n
        for i, (d, v) in enumerate(r.jours):
            h = 120 * v / maxi
            courant = d >= r.debut
            jour = "lmmjvsd"[date.fromisoformat(d).weekday()]
            barres += (f'<rect x="{i * largeur + 4:.1f}" y="{130 - h:.1f}" width="{largeur - 8:.1f}" height="{h:.1f}" rx="3" '
                       f'class="{"courant" if courant else "avant"}"><title>{e(d)} : {e(euros(v))}</title></rect>'
                       f'<text x="{i * largeur + largeur / 2:.1f}" y="148" text-anchor="middle" data-en="{"MTWTFSS"[date.fromisoformat(d).weekday()]}">{jour}</text>')

    def ligne_produit(p: dict, recul: bool = False) -> str:
        detail = (f"{p['u']} vendus (contre {p['u_avant']})" if recul else f"{p['u']} vendus")
        return f"<tr><td>{e(p['nom'])}</td><td>{e(euros(p['ca']))}</td><td>{e(detail)}</td></tr>"

    changements = "".join(
        f"<tr><td>{e(c['nom'])}</td><td>{e(euros(c['ancien']))} → {e(euros(c['nouveau']))}</td>"
        f"<td>{e(pct(c['nouveau'] / c['ancien'] - 1, signe=True))}</td>"
        f"<td>{e(pct(c['effet_ventes'], signe=True) + ' de ventes/jour') if c['effet_ventes'] is not None else 'trop récent pour mesurer'}</td></tr>"
        for c in r.changements[:10]
    ) or '<tr><td colspan="4" class="doux">Aucun changement de prix sur les 4 dernières semaines.</td></tr>'

    alertes = "".join(f'<li class="{e(a["gravite"])}">{e(a["message"])}</li>' for a in r.alertes[:8]) \
        or '<li class="doux">Aucune alerte cette semaine.</li>'
    positions = " · ".join(f"{n} {e(k)}" for k, n in r.positions.items() if n)
    canaux_html = "".join(
        f"<tr><td>{e(c['nom'])}</td><td>{e(euros(c['ca']))}</td><td>{_evolution(c['ca'], c['ca_avant']) or '—'}</td>"
        f"<td>{e(euros(c['marge'])) if c['marge'] is not None else '—'}</td>"
        f"<td>{c['etiquettes'] if c['etiquettes'] is not None else '—'}</td></tr>" for c in r.par_canal)
    if r.precision:
        p = r.precision
        precision_html = e(f"Sur des semaines que le modèle n'avait pas vues, l'erreur de prévision des ventes hebdomadaires est de "
                           f"{pct(p['erreur_modele_semaine'])}, contre {pct(p['erreur_naive_semaine'])} pour une méthode naïve "
                           f"(moyenne des 4 semaines précédentes), soit {pct(p['gain'])} d'erreur en moins.")
    else:
        precision_html = "Pas encore assez d'historique pour mesurer la qualité des prévisions (8 semaines minimum)."
    actions = "".join(f"<li>{e(a)}</li>" for a in r.actions)

    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rapport hebdomadaire · {e(boutique)} · semaine du {e(_date_fr(r.debut))}</title>
<style>
 body {{ font: 15px/1.5 system-ui, sans-serif; color: #1f2328; max-width: 860px; margin: 2rem auto; padding: 0 1rem; }}
 h1 {{ font-size: 1.5rem; margin: 0; }} h2 {{ font-size: 1.1rem; margin: 1.8rem 0 .5rem; }}
 .doux {{ color: #59636e; }} .sous {{ color: #59636e; margin: .2rem 0 1.2rem; }}
 .kpis {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: .75rem; }}
 .kpi {{ border: 1px solid #d1d9e0; border-radius: 10px; padding: .8rem 1rem; }}
 .kpi b {{ display: block; font-size: 1.5rem; }} .kpi span {{ font-size: .82rem; }}
 .plus {{ color: #1a7f5a; }} .moins {{ color: #c4432b; }}
 .actions {{ background: #f0f6ff; border-left: 4px solid #0969da; padding: .8rem 1rem .8rem 2rem; border-radius: 6px; }}
 .actions li {{ margin: .3rem 0; }}
 table {{ border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }}
 td, th {{ text-align: left; padding: .4rem .5rem; border-bottom: 1px solid #eef1f4; }}
 svg text {{ fill: #59636e; font-size: 11px; }} rect.courant {{ fill: #0969da; }} rect.avant {{ fill: #c8d1da; }}
 ul.alertes {{ padding-left: 1.2rem; }} li.urgent {{ color: #c4432b; }} li.attention {{ color: #9a6700; }}
 footer {{ color: #59636e; font-size: .8rem; margin-top: 2rem; }}
 @media print {{ body {{ margin: 0; }} h2 {{ break-after: avoid; }} }}
</style></head><body>
<h1>Rapport hebdomadaire · {e(boutique)}</h1>
<p class="sous">Du {e(_date_fr(r.debut))} au {e(_date_fr(r.fin))}, comparé aux 7 jours précédents. Tous canaux.</p>

<h2>À faire cette semaine</h2>
<ol class="actions">{actions}</ol>

<h2>Chiffres clés</h2>
<div class="kpis">
 <div class="kpi"><span>Chiffre d'affaires</span><b>{e(euros(r.ca))}</b>{_evolution(r.ca, r.ca_avant)}</div>
 <div class="kpi"><span>Unités vendues</span><b>{r.unites}</b>{_evolution(r.unites, r.unites_avant)}</div>
 <div class="kpi"><span>Marge brute {e(taux_marge)}</span><b>{e(euros(r.marge)) if r.marge is not None else "—"}</b>{_evolution(r.marge, r.marge_avant)}</div>
</div>
<p class="doux">Part du chiffre d'affaires réalisée en promotion : {e(pct(r.part_promo))}.
Recommandations de prix en attente : {r.nb_recommandations}.</p>

<h2>Par canal</h2>
<table><tr><th>Canal</th><th>Chiffre d'affaires</th><th>Évolution</th><th>Marge</th><th>Étiquettes changées</th></tr>{canaux_html}</table>

<h2>Ventes par jour</h2>
<svg viewBox="0 0 640 155" width="100%" role="img" aria-label="Chiffre d'affaires par jour, 14 derniers jours">{barres}</svg>
<p class="doux">En bleu, la semaine du rapport ; en gris, la semaine précédente.</p>

<h2>Produits qui portent la semaine</h2>
<table>{"".join(ligne_produit(p) for p in r.top)}</table>

<h2>Produits en recul</h2>
<table>{"".join(ligne_produit(p, True) for p in r.en_recul) or '<tr><td class="doux">Aucun recul notable.</td></tr>'}</table>

<h2>Changements de prix (4 dernières semaines) et effet sur les ventes</h2>
<table><tr><th>Produit</th><th>Prix</th><th>Variation</th><th>Effet mesuré</th></tr>{changements}</table>
<p class="doux">Effet = ventes par jour depuis le changement comparées aux 14 jours d'avant. Mesuré à partir de 7 jours de recul.</p>

<h2>Face aux concurrents</h2>
<p>{positions or "Pas de prix concurrents enregistrés."}</p>

<h2>Qualité des prévisions</h2>
<p>{precision_html}</p>

<h2>Alertes de la semaine</h2>
<ul class="alertes">{alertes}</ul>

<footer>Généré par Curseur · {e(_date_fr(r.fin))} · données de la boutique, traitées en local.</footer>
</body></html>"""
