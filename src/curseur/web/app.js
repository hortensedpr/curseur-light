/* Curseur : interface web locale.
   Tout le texte affiché passe par textContent (jamais innerHTML) : aucune donnée importée ne peut injecter de code. */
(() => {
  "use strict";

  const JETON = document.querySelector('meta[name="curseur-jeton"]').content;
  const main = document.getElementById("contenu");
  let pageCourante = "accueil";
  let canalCourant = "web";
  let listeCanaux = [];

  async function chargerCanaux() { listeCanaux = await api("GET", "/api/canaux"); return listeCanaux; }
  function selecteurCanal(surChangement) {
    const choix = h("select", { "aria-label": "Canal de vente", classe: "selecteur-canal" },
      listeCanaux.filter(c => c.actif).map(c => h("option", { value: c.code, texte: `${c.type === "magasin" ? "🏬" : "🌐"} ${c.nom}` })));
    choix.value = canalCourant;
    choix.addEventListener("change", () => { canalCourant = choix.value; surChangement(); });
    return choix;
  }

  // ---------------------------------------------------------------- outils
  const FINE = " ";
  const euros = v => v == null ? "—" : (LANGUE === "en" ? (v < 0 ? "-€" : "€") + Math.abs(v).toLocaleString(LOC, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : v.toLocaleString(LOC, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €");
  const pct = (v, signe = false) => v == null ? "—" : `${signe && v > 0 ? "+" : ""}${Math.round(v).toLocaleString(LOC)}${FINE}%`;
  const nombre = (v, d = 1) => v == null ? "—" : v.toLocaleString(LOC, { maximumFractionDigits: d });
  const dateFr = d => new Date(d + "T12:00:00").toLocaleDateString(LOC, { day: "numeric", month: "long" });

  function h(tag, attrs = {}, ...enfants) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "texte") n.textContent = v;
      else if (k === "classe") n.className = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : v);
    }
    enfants.flat(Infinity).forEach(e => { if (e != null && e !== false) n.append(e); });
    return n;
  }
  // Remplace le contenu d'un élément en ignorant les valeurs vides (null, false).
  const remplir = (el, ...enfants) => el.replaceChildren(...enfants.flat(Infinity).filter(e => e != null && e !== false));
  const NS = "http://www.w3.org/2000/svg";
  function s(tag, attrs = {}, texte) {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    if (texte != null) n.textContent = texte;
    return n;
  }

  function notifier(message, erreur = false) {
    const zone = document.getElementById("notification");
    zone.textContent = message;
    zone.className = erreur ? "erreur" : "";
    zone.hidden = false;
    clearTimeout(notifier.minuteur);
    notifier.minuteur = setTimeout(() => { zone.hidden = true; }, erreur ? 7000 : 4000);
  }

  async function api(methode, chemin, corps) {
    const options = { method: methode, headers: { "X-Curseur-Jeton": JETON } };
    if (corps !== undefined) { options.headers["Content-Type"] = "application/json"; options.body = JSON.stringify(corps); }
    let reponse;
    try { reponse = await fetch(chemin, options); }
    catch { notifier("Curseur ne répond plus. Vérifiez que l'application est toujours lancée.", true); throw new Error("réseau"); }
    const donnees = await reponse.json().catch(() => ({}));
    if (!reponse.ok) { notifier(donnees.erreur || "Une erreur est survenue.", true); throw new Error(donnees.erreur); }
    return donnees;
  }

  function evolution(actuel, avant) {
    if (actuel == null || !avant) return h("span", { classe: "evol" });
    const v = (actuel / avant - 1) * 100;
    return h("span", { classe: `evol ${v >= 0 ? "hausse" : "baisse"}`, texte: `${pct(v, true)} vs 7 jours précédents` });
  }
  const etiquetteVariation = v => h("span", { classe: `etiq ${v > 0.05 ? "hausse" : v < -0.05 ? "baisse" : "neutre"}`, texte: Math.abs(v) < 0.05 ? "inchangé" : pct(v, true) });
  const etiquettePosition = p => h("span", { classe: `etiq ${p.startsWith("plus") ? "baisse" : p.startsWith("moins") ? "hausse" : "neutre"}`, texte: p });
  const titre = (texte, sousTitre) => [h("h1", { texte }), sousTitre ? h("p", { classe: "sous-titre", texte: sousTitre }) : null];

  // ---------------------------------------------------------------- navigation
  const pages = { accueil: pageAccueil, prix: pagePrix, promotions: pagePromotions, alertes: pageAlertes,
                  rapports: pageRapports, donnees: pageDonnees, reglages: pageReglages, canaux: pageCanaux };

  async function afficher() {
    const [nom, param] = (location.hash.slice(1) || "accueil").split("/");
    pageCourante = pages[nom] ? nom : "accueil";
    document.querySelectorAll("nav a").forEach(a =>
      a.dataset.page === pageCourante ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
    fermerPanneau();
    remplir(main, h("p", { classe: "vide", texte: "Chargement…" }));
    try { await chargerCanaux(); await pages[pageCourante](param ? decodeURIComponent(param) : undefined); }
    catch (e) { remplir(main, h("p", { classe: "vide", texte: "Impossible d'afficher cette page pour le moment." })); }
    main.focus({ preventScroll: true });
    rafraichirPastilles();
  }
  window.addEventListener("hashchange", afficher);

  async function rafraichirPastilles() {
    try {
      const alertes = await api("GET", "/api/alertes?non_lues=1");
      const p = document.getElementById("pastille-alertes");
      p.textContent = alertes.length; p.hidden = !alertes.length;
    } catch { /* silencieux */ }
  }

  // ---------------------------------------------------------------- accueil
  async function pageAccueil() {
    const d = await api("GET", "/api/accueil");
    document.getElementById("boutique").textContent = d.boutique;
    if (d.vide) return remplir(main, bienvenue());

    const kpi = (etiquette, valeur, evol) => h("div", { classe: "carte kpi" },
      h("div", { classe: "etiquette", texte: etiquette }), h("div", { classe: "valeur", texte: valeur }), evol);
    const pastille = document.getElementById("pastille-prix");
    pastille.textContent = d.nb_recommandations; pastille.hidden = !d.nb_recommandations;

    remplir(main, 
      ...titre("Bonjour 👋", `Voici l'essentiel de la semaine pour ${d.boutique} (7 derniers jours, au ${dateFr(d.date)}).`),
      h("div", { classe: "grille g4" },
        kpi("Chiffre d'affaires", euros(d.ca), evolution(d.ca, d.ca_avant)),
        kpi("Marge brute", euros(d.marge), evolution(d.marge, d.marge_avant)),
        kpi("Unités vendues", nombre(d.unites, 0), evolution(d.unites, d.unites_avant)),
        kpi("Gain possible", d.gain_potentiel_semaine > 0 ? `+${euros(d.gain_potentiel_semaine)}` : "—",
            h("span", { classe: "evol", texte: `par semaine avec ${d.nb_recommandations} prix conseillés` }))),
      h("div", { classe: "grille g2" },
        h("section", { classe: "carte", "aria-labelledby": "t-att" },
          h("h2", { id: "t-att", texte: "Ce qui demande votre attention" }),
          d.alertes.length ? d.alertes.map(ligneAlerte) : h("p", { classe: "vide", texte: "Rien d'urgent. Tout est sous contrôle ✓" }),
          d.nb_alertes > d.alertes.length ? h("a", { href: "#alertes", texte: `Voir les ${d.nb_alertes} alertes` }) : null),
        h("section", { classe: "carte", "aria-labelledby": "t-opp" },
          h("h2", { id: "t-opp", texte: "Meilleures opportunités de prix" }),
          h("p", { classe: "aide", texte: "Les changements qui rapportent le plus de marge, selon vos ventes et vos concurrents." }),
          d.opportunites.length ? h("table", {}, h("tbody", {}, d.opportunites.map(o => h("tr", { onclick: () => ouvrirProduit(o.sku) },
            h("td", {}, h("span", { classe: "nom-produit", texte: o.nom })),
            h("td", { classe: "n", texte: `${euros(o.prix_actuel)} → ${euros(o.prix_recommande)}` }),
            h("td", { classe: "n" }, h("span", { classe: "etiq hausse", texte: `+${euros(o.gain_estime_jour * 7)}/sem.` }))))))
            : h("p", { classe: "vide", texte: "Vos prix sont déjà bien placés." }),
          h("p", {}, h("a", { href: "#prix", texte: "Voir tous les prix conseillés →" })))),
      h("div", { classe: "grille g2" },
        h("section", { classe: "carte", "aria-labelledby": "t-canaux" },
          h("h2", { id: "t-canaux", texte: "Par canal (7 derniers jours)" }),
          h("table", {}, h("tbody", {}, d.par_canal.map(c => h("tr", { onclick: () => { canalCourant = c.code; location.hash = "#prix"; } },
            h("td", {}, `${c.type === "magasin" ? "🏬" : "🌐"} `, h("span", { classe: "nom-produit", texte: c.nom })),
            h("td", { classe: "n", texte: euros(c.ca) }), h("td", { classe: "n" }, evolution(c.ca, c.ca_avant))))))),
        blocPrecision()),
      d.mode_auto ? h("p", { classe: "aide", texte: "Mode automatique actif : les prix conseillés avec une confiance moyenne ou bonne sont appliqués toutes les 30 minutes, sur tous les canaux." }) : null,
    );
  }

  function blocPrecision() {
    const zone = h("section", { classe: "carte", "aria-labelledby": "t-prec" },
      h("h2", { id: "t-prec", texte: "Qualité des prévisions" }), h("p", { classe: "aide", texte: "Calcul en cours…" }));
    api("GET", "/api/modele/precision").then(p => {
      if (!p.unites) return remplir(zone, zone.firstChild, h("p", { classe: "aide", texte: "Il faut au moins 8 semaines de ventes pour mesurer la qualité des prévisions." }));
      remplir(zone, zone.firstChild,
        h("div", { classe: "rangee" },
          h("div", { classe: "kpi" }, h("div", { classe: "etiquette", texte: "Erreur du modèle" }), h("div", { classe: "valeur", texte: pct(p.erreur_modele_semaine * 100) })),
          h("div", { classe: "kpi" }, h("div", { classe: "etiquette", texte: "Méthode naïve" }), h("div", { classe: "valeur", texte: pct(p.erreur_naive_semaine * 100) }))),
        h("p", { classe: "aide", texte: `Erreur sur les ventes hebdomadaires, mesurée sur des semaines que le modèle n'avait pas vues (${nombre(p.unites, 0)} unités). Le modèle apprend en continu de chaque vente, sur chaque canal.` }));
    }).catch(() => {});
    return zone;
  }

  function bienvenue() {
    return h("section", { classe: "carte bienvenue" },
      h("h1", { texte: "Bienvenue dans Curseur" }),
      h("p", { classe: "sous-titre", texte: "Des prix justes, au bon moment, sans tableur ni jargon." }),
      h("ol", { classe: "etapes" },
        h("li", { texte: "Importez votre catalogue (export Shopify, WooCommerce ou CSV)." }),
        h("li", { texte: "Importez votre historique de ventes : plus il est long, plus les conseils sont précis." }),
        h("li", { texte: "Ajoutez les prix de vos concurrents (fichier, page web ou API)." }),
        h("li", { texte: "Consultez les prix conseillés, appliquez-les, exportez-les vers votre boutique." })),
      h("div", { classe: "rangee" },
        h("a", { classe: "bouton", href: "#donnees", texte: "Importer mes données" }),
        h("button", { type: "button", classe: "bouton discret", texte: "Essayer avec une boutique de démo",
          onclick: async () => { await api("POST", `/api/demo?langue=${LANGUE}`); notifier("Boutique de démo chargée (données fictives)."); afficher(); } })));
  }

  // ---------------------------------------------------------------- prix
  async function pagePrix(skuOuvert) {
    const produits = await api("GET", `/api/produits?canal=${encodeURIComponent(canalCourant)}`);
    const infoCanal = listeCanaux.find(c => c.code === canalCourant) || {};
    const selection = new Set();
    let filtre = "", seulementChangements = true;

    const bouton = h("button", { type: "button", classe: "bouton", disabled: true, texte: "Appliquer la sélection",
      onclick: async () => {
        const r = await api("POST", "/api/appliquer", { skus: [...selection], canal: canalCourant });
        notifier(infoCanal.type === "magasin"
          ? `${r.appliques} prix mis à jour. Imprimez la fiche d'étiquettes du magasin (page Canaux).`
          : `${r.appliques} prix mis à jour. Pensez à exporter vers votre boutique (page Données).`);
        afficher();
      } });
    const corps = h("tbody");
    const majBouton = () => { bouton.disabled = !selection.size; bouton.textContent = selection.size ? `Appliquer ${selection.size} prix` : "Appliquer la sélection"; };

    function dessiner() {
      const lignes = produits.filter(p => (!seulementChangements || p.reco.changement)
        && (p.nom.toLowerCase().includes(filtre) || p.sku.toLowerCase().includes(filtre)))
        .sort((a, b) => (b.reco.gain_estime_jour || 0) - (a.reco.gain_estime_jour || 0));
      remplir(corps, ...lignes.map(p => {
        const r = p.reco;
        const case_ = h("input", { type: "checkbox", "aria-label": `Sélectionner ${p.nom}`, disabled: !r.changement,
          onclick: e => e.stopPropagation(),
          onchange: e => { e.target.checked ? selection.add(p.sku) : selection.delete(p.sku); ligne.classList.toggle("selection", e.target.checked); majBouton(); } });
        case_.checked = selection.has(p.sku);
        const ligne = h("tr", { classe: selection.has(p.sku) ? "selection" : "", onclick: () => ouvrirProduit(p.sku) },
          h("td", {}, case_),
          h("td", {}, h("span", { classe: "nom-produit", texte: p.nom }), h("span", { classe: "sku", texte: `${p.sku} · ${p.categorie}` })),
          h("td", { classe: "n", texte: euros(p.prix) }),
          h("td", { classe: "n" }, h("strong", { texte: euros(r.prix_recommande) }), " ", etiquetteVariation(r.variation)),
          h("td", { classe: "n", texte: r.marge_recommandee != null ? pct(r.marge_recommandee) : "—" }),
          h("td", {}, etiquettePosition(p.marche.position)),
          h("td", { classe: "n", texte: r.gain_estime_jour ? `${r.gain_estime_jour > 0 ? "+" : ""}${euros(r.gain_estime_jour * 7)}` : "—" }),
          h("td", {}, h("span", { classe: `etiq ${r.confiance}`, texte: r.confiance })));
        return ligne;
      }));
      if (!lignes.length) remplir(corps, h("tr", {}, h("td", { colspan: 8, classe: "vide", texte: seulementChangements ? "Aucun changement conseillé pour l'instant : vos prix sont bien placés." : "Aucun produit ne correspond." })));
    }

    const nbChangements = produits.filter(p => p.reco.changement).length;
    remplir(main, 
      ...titre("Prix conseillés", `${nbChangements} produit(s) sur ${produits.length} gagneraient à changer de prix sur ce canal. Cliquez sur un produit pour comprendre pourquoi.`),
      h("div", { classe: "carte" },
        h("div", { classe: "rangee" }, h("label", { texte: "Canal :" }), selecteurCanal(() => afficher()),
          infoCanal.type === "magasin" ? h("span", { classe: "aide", texte: infoCanal.frequence_etiquettes
            ? `Étiquettes papier : un changement tous les ${infoCanal.frequence_etiquettes} jours au plus, et seulement s'il vaut la peine.`
            : "Étiquettes électroniques : les prix peuvent changer à tout moment." }) : null),
        h("div", { classe: "rangee" },
          h("input", { type: "search", placeholder: "Rechercher un produit…", "aria-label": "Rechercher un produit",
            oninput: e => { filtre = e.target.value.toLowerCase(); dessiner(); } }),
          h("label", {}, h("input", { type: "checkbox", checked: true, onchange: e => { seulementChangements = e.target.checked; dessiner(); } }), " Seulement les changements conseillés"),
          h("span", { classe: "espace" }),
          h("button", { type: "button", classe: "bouton discret", texte: "Tout sélectionner",
            onclick: () => { produits.filter(p => p.reco.changement && (p.reco.gain_estime_jour || 0) >= 0).forEach(p => selection.add(p.sku)); majBouton(); dessiner(); } }),
          bouton),
        h("div", { classe: "defile" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}), h("th", { texte: "Produit" }), h("th", { classe: "n", texte: "Prix actuel" }),
            h("th", { classe: "n", texte: "Prix conseillé" }), h("th", { classe: "n", texte: "Marge" }), h("th", { texte: "Marché" }),
            h("th", { classe: "n", texte: "Gain / semaine" }), h("th", { texte: "Confiance" }))),
          corps))),
      h("p", { classe: "aide", texte: "Les prix conseillés respectent toujours vos réglages : marge minimale, variation maximale, fourchette du marché. « Gain / semaine » est une estimation, fondée sur vos ventes passées." }));
    dessiner();
    if (skuOuvert) ouvrirProduit(skuOuvert);
  }

  // ---------------------------------------------------------------- panneau produit
  function fermerPanneau() { document.querySelectorAll(".panneau").forEach(p => p.remove()); }
  document.addEventListener("keydown", e => { if (e.key === "Escape") fermerPanneau(); });

  async function ouvrirProduit(sku) {
    fermerPanneau();
    const d = await api("GET", `/api/produits/${encodeURIComponent(sku)}`);
    const p = d.produit, m = d.marche, dem = d.demande;
    const r = d.canaux.find(c => c.canal === canalCourant) || d.reco;
    const champ = (nom, etiquette, valeur, aide) => h("div", { classe: "champ" },
      h("label", { for: `r-${nom}`, texte: etiquette }),
      h("input", { type: "number", step: "0.01", min: "0", id: `r-${nom}`, name: nom, value: valeur ?? "" }),
      aide ? h("p", { classe: "aide", texte: aide }) : null);
    const formulaire = h("form", { onsubmit: async e => {
      e.preventDefault();
      const f = new FormData(e.target);
      await api("POST", `/api/produits/${encodeURIComponent(sku)}/reglages`, Object.fromEntries(f.entries()));
      notifier("Réglages du produit enregistrés."); ouvrirProduit(sku);
    } },
      champ("cout", "Coût de revient (€)", p.cout, "Indispensable pour calculer la marge."),
      champ("prix_min", "Prix minimum (€)", p.prix_min, "Facultatif : jamais en dessous."),
      champ("prix_max", "Prix maximum (€)", p.prix_max, "Facultatif : jamais au-dessus."),
      champ("stock", "Stock", p.stock),
      h("button", { classe: "bouton discret", type: "submit", texte: "Enregistrer" }));

    const panneau = h("aside", { classe: "panneau", "aria-label": `Détail de ${p.nom}` },
      h("button", { type: "button", classe: "bouton discret petit fermer", texte: "Fermer ✕", onclick: fermerPanneau }),
      h("h2", { texte: p.nom }), h("p", { classe: "aide", texte: `${p.sku} · ${p.categorie} · stock : ${p.stock ?? "—"} · canal : ${r.canal_nom}` }),
      h("div", { classe: "carte" },
        h("div", { classe: "rangee" }, h("span", { classe: "prix-grand", texte: euros(r.prix_actuel) }), h("span", { classe: "fleche", texte: "→" }),
          h("span", { classe: "prix-grand", texte: euros(r.prix_recommande) }), etiquetteVariation(r.variation)),
        h("p", { classe: "aide", texte: `Confiance ${r.confiance}. Marge : ${pct(r.marge_actuelle)} → ${pct(r.marge_recommandee)}.` + (r.gain_estime_jour ? ` Gain estimé : ${euros(r.gain_estime_jour * 7)} par semaine.` : "") }),
        h("h3", { texte: "Pourquoi ?" }),
        h("ul", { classe: "raisons" }, r.raisons.map(t => h("li", { texte: t }))),
        h("div", { classe: "rangee" },
          r.changement ? h("button", { type: "button", classe: "bouton", texte: `Appliquer ${euros(r.prix_recommande)}`,
            onclick: async () => { await api("POST", "/api/appliquer", { skus: [sku], canal: canalCourant }); notifier("Prix mis à jour."); afficher(); } }) : null,
          h("button", { type: "button", classe: "bouton discret", texte: "Fixer un autre prix…",
            onclick: async () => {
              const v = prompt(T(`Nouveau prix pour « ${p.nom} » (en €) :`), dec(r.prix_recommande));
              if (v == null) return;
              await api("POST", `/api/produits/${encodeURIComponent(sku)}/prix`, { prix: v, canal: canalCourant });
              notifier("Prix mis à jour."); afficher();
            } }),
          h("a", { classe: "bouton discret", href: `#promotions/${encodeURIComponent(sku)}`, texte: "Simuler une promo" }))),
      h("h3", { texte: "Prix par canal" }),
      h("div", { classe: "defile" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", { texte: "Canal" }), h("th", { classe: "n", texte: "Actuel" }), h("th", { classe: "n", texte: "Conseillé" }),
          h("th", { classe: "n", texte: "Ventes/j" }), h("th", { classe: "n", texte: "Réf. promo 30 j" }))),
        h("tbody", {}, d.canaux.map(c => h("tr", { classe: c.canal === canalCourant ? "selection" : "", onclick: () => { canalCourant = c.canal; ouvrirProduit(sku); } },
          h("td", { texte: c.canal_nom }), h("td", { classe: "n", texte: euros(c.prix_actuel) }),
          h("td", { classe: "n" }, c.changement ? h("span", {}, euros(c.prix_recommande), " ", etiquetteVariation(c.variation))
            : h("span", { classe: "aide", texte: c.prochain_changement ? `étiquette : ${dateFr(c.prochain_changement)}` : "inchangé" })),
          h("td", { classe: "n", texte: nombre(c.ventes_jour_28j) }), h("td", { classe: "n", texte: euros(c.prix_reference_30j) })))))),
      h("p", { classe: "aide", texte: "« Réf. promo 30 j » : prix le plus bas des 30 derniers jours, à afficher avec toute annonce de réduction (art. L112-1-1 du Code de la consommation)." }),
      r.modele ? [h("h3", { texte: "Ce que le modèle a appris (ce canal)" }), h("dl", { classe: "chiffres" },
        h("dt", { texte: "Sensibilité au prix" }), h("dd", { texte: `${nombre(r.modele.elasticite, 2)} ± ${nombre(r.modele.ecart_type_elasticite, 2)}` }),
        h("dt", { texte: "Tendance à prix constant" }), h("dd", { texte: `${pct(r.modele.tendance_annuelle, true)} par an` }),
        h("dt", { texte: "Effet du samedi / dimanche" }), h("dd", { texte: `${pct(r.modele.effet_samedi, true)} / ${pct(r.modele.effet_dimanche, true)}` }),
        h("dt", { texte: "Jours observés" }), h("dd", { texte: `${r.modele.n_jours}${r.modele.mur ? "" : " (encore en apprentissage)"}` }))] : null,
      h("h3", { texte: "Ventes et prix (90 jours, tous canaux)" }), graphiqueVentes(d.ventes), graphiquePrix(d.ventes, d.concurrents),
      h("h3", { texte: "Marché" }),
      Object.keys(m.prix).length ? h("dl", { classe: "chiffres" },
        Object.entries(m.prix).flatMap(([c, v]) => [h("dt", { texte: c }), h("dd", { texte: euros(v) })]),
        h("dt", { texte: "Fourchette du marché" }), h("dd", { texte: m.fourchette ? `${euros(m.fourchette[0])} – ${euros(m.fourchette[1])}` : "—" }))
        : h("p", { classe: "aide", texte: "Aucun prix concurrent récent. Ajoutez-en dans la page Données." }),
      h("h3", { texte: "Demande" }),
      h("dl", { classe: "chiffres" },
        h("dt", { texte: "Ventes par jour" }), h("dd", { texte: `${nombre(dem.moyenne_jour_7j)} (7 j) · ${nombre(dem.moyenne_jour_28j)} (28 j)` }),
        h("dt", { texte: "Tendance sur 28 jours" }), h("dd", { texte: dem.tendance != null ? pct(dem.tendance, true) : "—" }),
        h("dt", { texte: "Stock restant" }), h("dd", { texte: dem.couverture_jours != null ? `environ ${nombre(dem.couverture_jours, 0)} jours de ventes` : "—" }),
        h("dt", { texte: "Sensibilité au prix" }), h("dd", { texte: `${nombre(dem.elasticite, 2)} (${dem.source_elasticite}) : ${dem.elasticite_en_clair}` }),
        d.promo_passees ? [h("dt", { texte: "Promos passées" }), h("dd", { texte: `${pct(d.promo_passees.hausse_ventes, true)} de ventes en moyenne, à ${pct(-d.promo_passees.remise_moyenne)}` })] : null),
      h("h3", { texte: "Réglages de ce produit" }), formulaire);
    document.body.append(panneau);
    panneau.querySelector(".fermer").focus();
  }

  function graphiqueVentes(ventes) {
    if (!ventes.length) return h("p", { classe: "aide", texte: "Pas encore de ventes enregistrées." });
    const L = 520, H = 120, max = Math.max(...ventes.map(v => v.quantite), 1), n = 90;
    const debut = new Date(ventes[0].date + "T12:00:00"), fin = new Date(ventes.at(-1).date + "T12:00:00");
    const jours = Math.max(1, Math.round((fin - debut) / 864e5) + 1), larg = L / Math.max(jours, 30);
    const svg = s("svg", { viewBox: `0 0 ${L} ${H + 16}`, class: "graphique", role: "img", "aria-label": "Unités vendues par jour" });
    ventes.forEach(v => {
      const i = Math.round((new Date(v.date + "T12:00:00") - debut) / 864e5), hauteur = H * v.quantite / max;
      const b = s("rect", { x: i * larg, y: H - hauteur, width: Math.max(1, larg - 1), height: hauteur, class: v.promo ? "barre-promo" : "barre-vente" });
      b.append(s("title", {}, `${dateFr(v.date)} : ${v.quantite} vendu(s)${v.promo ? " (promo)" : ""}`)); svg.append(b);
    });
    svg.append(s("text", { x: 0, y: H + 13 }, dateFr(ventes[0].date)), s("text", { x: L, y: H + 13, "text-anchor": "end" }, dateFr(ventes.at(-1).date)));
    return h("div", {}, svg, h("div", { classe: "legende" }, legende("var(--accent)", "unités vendues / jour"), legende("var(--attention)", "jours de promo")));
  }

  function graphiquePrix(ventes, concurrents) {
    const points = ventes.map(v => ({ d: v.date, p: v.prix }));
    if (points.length < 2) return null;
    const tous = [...points.map(x => x.p), ...concurrents.map(c => c.prix)];
    const bas = Math.min(...tous) * 0.95, haut = Math.max(...tous) * 1.05, L = 520, H = 120;
    const t0 = new Date(points[0].d + "T12:00:00").getTime(), t1 = new Date(points.at(-1).d + "T12:00:00").getTime() || t0 + 1;
    const X = d => L * (new Date(d + "T12:00:00").getTime() - t0) / Math.max(1, t1 - t0), Y = v => H - H * (v - bas) / (haut - bas);
    const svg = s("svg", { viewBox: `0 0 ${L} ${H + 16}`, class: "graphique", role: "img", "aria-label": "Prix payé et prix des concurrents" });
    const parConc = {};
    concurrents.filter(c => c.date >= points[0].d).forEach(c => (parConc[c.concurrent] ||= []).push(c));
    Object.entries(parConc).forEach(([nom, serie]) => {
      const chemin = s("path", { d: serie.map((c, i) => `${i ? "L" : "M"}${X(c.date).toFixed(1)} ${Y(c.prix).toFixed(1)}`).join(""), class: "ligne-conc" });
      chemin.append(s("title", {}, nom)); svg.append(chemin);
    });
    svg.append(s("path", { d: points.map((x, i) => `${i ? "L" : "M"}${X(x.d).toFixed(1)} ${Y(x.p).toFixed(1)}`).join(""), class: "ligne-prix" }));
    svg.append(s("text", { x: 0, y: H + 13 }, `${euros(bas)} – ${euros(haut)}`));
    return h("div", {}, svg, h("div", { classe: "legende" }, legende("var(--texte)", "votre prix payé"), legende("var(--baisse)", "concurrents (pointillés)")));
  }
  function legende(couleur, texte) { const e = h("span", { texte }); e.style.setProperty("--c", couleur); return e; }

  // ---------------------------------------------------------------- promotions
  async function pagePromotions(skuInitial) {
    const produits = await api("GET", "/api/produits");
    if (!produits.length) return remplir(main, ...titre("Promotions"), h("p", { classe: "vide", texte: "Importez d'abord vos produits." }));
    const choix = h("select", { id: "promo-produit", "aria-label": "Produit" }, produits.map(p => h("option", { value: p.sku, texte: `${p.nom} (${euros(p.prix)})` })));
    if (skuInitial) choix.value = skuInitial;
    const remise = h("input", { type: "range", min: 5, max: 50, step: 5, value: 20, id: "promo-remise" });
    const duree = h("input", { type: "number", min: 1, max: 60, value: 7, id: "promo-duree" });
    const libelleRemise = h("strong", { texte: `-20${FINE}%` });
    const resultat = h("div");
    const canalPromo = selecteurCanal(() => simuler());

    async function simuler() {
      libelleRemise.textContent = `-${remise.value}${FINE}%`;
      const d = await api("POST", "/api/promo/simuler", { sku: choix.value, remise: Number(remise.value), duree: Number(duree.value), canal: canalPromo.value });
      const sim = d.simulation, classe = sim.verdict.replace("à éviter", "a-eviter");
      const titres = { "rentable": "✓ Promo rentable", "neutre": "≈ Promo neutre", "à éviter": "✗ Promo à éviter", "inconnu": "? Coût manquant" };
      remplir(resultat, 
        h("div", { classe: `verdict ${classe}` }, h("div", { classe: "titre", texte: titres[sim.verdict] || sim.verdict }), h("p", { texte: sim.explication })),
        h("p", { classe: "mention-legale", texte: `⚖ ${sim.mention_legale}` }),
        h("div", { classe: "defile" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}), h("th", { classe: "n", texte: "Sans promo" }), h("th", { classe: "n", texte: `Avec -${sim.remise}${FINE}%` }))),
          h("tbody", {},
            h("tr", {}, h("td", { texte: "Prix" }), h("td", { classe: "n", texte: euros(sim.prix_promo / (1 - sim.remise / 100)) }), h("td", { classe: "n", texte: euros(sim.prix_promo) })),
            h("tr", {}, h("td", { texte: `Unités sur ${sim.duree_jours} jours` }), h("td", { classe: "n", texte: nombre(sim.ventes_sans, 0) }), h("td", { classe: "n", texte: nombre(sim.ventes_avec, 0) })),
            h("tr", {}, h("td", { texte: "Chiffre d'affaires" }), h("td", { classe: "n", texte: euros(sim.ca_sans) }), h("td", { classe: "n", texte: euros(sim.ca_avec) })),
            h("tr", {}, h("td", { texte: "Marge" }), h("td", { classe: "n", texte: euros(sim.marge_sans) }), h("td", { classe: "n" }, h("strong", { texte: euros(sim.marge_avec) })))))),
        h("p", { classe: "aide", texte: `Hausse de ventes prévue : ${pct(sim.hausse_prevue, true)}, d'après ${sim.source}. Hausse nécessaire pour ne pas perdre de marge : ${sim.hausse_necessaire != null ? pct(sim.hausse_necessaire, true) : "—"}.` }),
        d.meilleure && d.meilleure.remise !== sim.remise
          ? h("p", {}, "💡 Meilleure remise pour ce produit sur cette durée : ", h("strong", { texte: `-${d.meilleure.remise}${FINE}%` }), ` (marge ${euros(d.meilleure.marge_avec)}).`)
          : (!d.meilleure ? h("p", { classe: "aide", texte: "Aucune remise entre 5 et 40 % n'est rentable pour ce produit sur cette durée." }) : null));
    }
    [choix, duree].forEach(e => e.addEventListener("change", simuler));
    remise.addEventListener("input", () => { libelleRemise.textContent = `-${remise.value}${FINE}%`; });
    remise.addEventListener("change", simuler);

    remplir(main, 
      ...titre("Simulateur de promotion", "Avant de lancer une remise, vérifiez qu'elle rapporte plus qu'elle ne coûte."),
      h("div", { classe: "grille g2" },
        h("div", { classe: "carte" },
          h("div", { classe: "champ" }, h("label", { for: "promo-produit", texte: "Produit" }), choix),
          h("div", { classe: "champ" }, h("label", { texte: "Canal" }), canalPromo),
          h("div", { classe: "champ" }, h("label", { for: "promo-remise" }, "Remise : ", libelleRemise), remise),
          h("div", { classe: "champ" }, h("label", { for: "promo-duree", texte: "Durée (jours)" }), duree),
          h("p", { classe: "aide", texte: "Le calcul utilise l'effet réel de vos promotions passées quand il existe, sinon la sensibilité au prix du produit. Il tient aussi compte de votre stock." })),
        h("div", { classe: "carte" }, resultat)));
    simuler();
  }

  // ---------------------------------------------------------------- alertes
  function ligneAlerte(a) {
    return h("div", { classe: `alerte ${a.lue ? "lue" : ""}` },
      h("span", { classe: `etiq ${a.gravite}`, texte: a.gravite }),
      h("div", { classe: "texte" }, h("div", { texte: a.message }), h("span", { classe: "date", texte: dateFr(a.date) })),
      a.sku ? h("button", { type: "button", classe: "bouton discret petit", texte: "Voir", onclick: () => ouvrirProduit(a.sku) }) : null,
      !a.lue ? h("button", { type: "button", classe: "bouton discret petit", texte: "Marquer comme lue",
        onclick: async () => { await api("POST", `/api/alertes/${a.id}/lue`); afficher(); } }) : null);
  }

  async function pageAlertes() {
    const liste = await api("GET", "/api/alertes");
    remplir(main, 
      ...titre("Alertes", "Curseur vérifie toutes les 30 minutes les mouvements des concurrents, vos marges, vos stocks et la demande."),
      h("div", { classe: "rangee" }, h("button", { type: "button", classe: "bouton", texte: "Vérifier maintenant",
        onclick: async () => { const r = await api("POST", "/api/alertes/verifier"); notifier(`${r.nouvelles.length} nouvelle(s) alerte(s).`); afficher(); } }),
        h("span", { classe: "aide", texte: "Les seuils se règlent dans la page Réglages." })),
      h("div", { classe: "carte" }, liste.length ? liste.map(ligneAlerte) : h("p", { classe: "vide", texte: "Aucune alerte pour le moment." })));
  }

  // ---------------------------------------------------------------- rapports
  async function pageRapports() {
    const liste = await api("GET", "/api/rapports");
    const ouvrir = f => window.open(`/rapports/${encodeURIComponent(f)}?jeton=${encodeURIComponent(JETON)}`, "_blank", "noopener");
    remplir(main, 
      ...titre("Rapports hebdomadaires", "Une page imprimable : chiffres de la semaine, effet de vos changements de prix, alertes et trois actions à mener."),
      h("div", { classe: "rangee" }, h("button", { type: "button", classe: "bouton", texte: "Générer le rapport de la semaine",
        onclick: async () => { const r = await api("POST", "/api/rapports"); notifier("Rapport prêt."); ouvrir(r.fichier); afficher(); } })),
      h("div", { classe: "carte" }, h("h2", { texte: "Rapports enregistrés" }),
        liste.length ? h("ul", {}, liste.map(r => h("li", {}, h("a", { href: "#rapports", texte: r.fichier, onclick: e => { e.preventDefault(); ouvrir(r.fichier); } }))))
          : h("p", { classe: "vide", texte: "Aucun rapport pour l'instant." }),
        h("p", { classe: "aide", texte: "Astuce : pour recevoir le rapport automatiquement chaque lundi, programmez la commande « curseur rapport » (voir le guide)." })));
  }

  // ---------------------------------------------------------------- données
  async function pageDonnees() {
    const sources = await api("GET", "/api/sources");
    const depot = (type, titreDepot, aide) => {
      const bilan = h("div", { classe: "bilan" });
      const entree = h("input", { type: "file", accept: ".csv,text/csv", id: `fichier-${type}`, hidden: true,
        onchange: e => envoyer(e.target.files[0]) });
      async function envoyer(fichier) {
        if (!fichier) return;
        if (fichier.size > 20 * 1024 * 1024) return notifier("Fichier trop volumineux (20 Mo maximum).", true);
        const contenu = await fichier.text();
        const r = await api("POST", "/api/import", { type, contenu });
        remplir(bilan, h("p", { texte: `✓ ${r.resume}` }), r.nb_erreurs ? h("details", {}, h("summary", { texte: `${r.nb_erreurs} ligne(s) à vérifier` }), h("ul", {}, r.erreurs.map(t => h("li", { texte: t })))) : null);
        notifier("Import terminé.");
      }
      const zone = h("div", { classe: "depot", ondragover: e => { e.preventDefault(); zone.classList.add("survol"); },
        ondragleave: () => zone.classList.remove("survol"),
        ondrop: e => { e.preventDefault(); zone.classList.remove("survol"); envoyer(e.dataTransfer.files[0]); } },
        h("h3", { texte: titreDepot }), h("p", { classe: "aide", texte: aide }),
        h("button", { type: "button", classe: "bouton discret", texte: "Choisir un fichier", onclick: () => entree.click() }),
        h("p", { classe: "aide", texte: "ou glissez-le ici" }), entree, bilan);
      return zone;
    };
    const exporter = f => { location.href = `/api/export?format=${f}&jeton=${encodeURIComponent(JETON)}`; };

    remplir(main, 
      ...titre("Vos données", "Tout reste sur cet ordinateur. Rien n'est envoyé à Curseur ni à un tiers."),
      h("h2", { texte: "1. Importer" }),
      h("div", { classe: "grille g4" },
        depot("produits", "Catalogue", "Export produits Shopify ou WooCommerce, ou CSV : sku, nom, categorie, cout, prix, stock."),
        depot("ventes", "Historique de ventes", "Export des commandes Shopify ou WooCommerce, ou CSV : date, sku, quantite, prix_unitaire, promo. Les données de vos clients (noms, e-mails…) sont ignorées."),
        depot("concurrents", "Prix concurrents", "CSV : concurrent, sku, prix, date. Relevés manuels ou export d'un outil de veille.")),
      h("h2", { texte: "2. Exporter vos nouveaux prix vers la boutique" }),
      h("div", { classe: "carte rangee" },
        h("button", { type: "button", classe: "bouton", texte: "Fichier Shopify", onclick: () => exporter("shopify") }),
        h("button", { type: "button", classe: "bouton", texte: "Fichier WooCommerce", onclick: () => exporter("woocommerce") }),
        h("button", { type: "button", classe: "bouton discret", texte: "CSV simple", onclick: () => exporter("csv") }),
        h("p", { classe: "aide", texte: "Puis importez ce fichier dans votre back-office (Shopify : Produits › Importer, en cochant « Remplacer les produits existants »)." })),
      h("h2", { texte: "3. Collecte automatique des prix concurrents" }),
      blocSources(sources),
      h("h2", { texte: "4. Vos retours de test" }),
      h("div", { classe: "carte rangee" }, h("button", { type: "button", classe: "bouton discret", texte: "Télécharger les avis enregistrés",
        onclick: async () => { const r = await api("GET", "/api/retours"); telecharger("curseur-retours.json", JSON.stringify(r, null, 2)); } })),
      h("h2", { texte: "Zone sensible" }),
      h("div", { classe: "carte zone-danger rangee" }, h("p", { texte: "Effacer toutes les données de Curseur sur cet ordinateur (produits, ventes, prix, rapports)." }),
        h("button", { type: "button", classe: "bouton danger", texte: "Tout effacer",
          onclick: async () => {
            const c = prompt(T("Cette action est définitive. Tapez SUPPRIMER pour confirmer :"));
            if (c !== "SUPPRIMER") return;
            await api("POST", "/api/donnees/supprimer", { confirmation: c }); notifier("Toutes les données ont été effacées."); location.hash = "#accueil"; afficher();
          } })));
  }

  function telecharger(nom, texte) {
    const lien = h("a", { href: URL.createObjectURL(new Blob([texte], { type: "application/json" })), download: nom });
    document.body.append(lien); lien.click(); lien.remove();
  }

  function blocSources(sources) {
    const type = h("select", { id: "src-type" }, h("option", { value: "scraping", texte: "Pages produits d'un site concurrent" }), h("option", { value: "api", texte: "API d'un service de veille prix" }));
    const nom = h("input", { type: "text", id: "src-nom", placeholder: "Nom du concurrent", required: true });
    const lignes = h("textarea", { id: "src-lignes", rows: 4, placeholder: "Une ligne par produit : SKU ; adresse de la page\nCAF-ETH-250 ; https://exemple-concurrent.fr/produits/ethiopie" });
    const url = h("input", { type: "url", id: "src-url", placeholder: "https://api.exemple.com/prix?ref={sku}", hidden: true });
    const chemin = h("input", { type: "text", id: "src-chemin", placeholder: "Chemin du prix, ex. data.price", hidden: true });
    const aideLegale = h("p", { classe: "aide", texte: "⚠ Vérifiez les conditions d'utilisation du site : beaucoup interdisent la collecte automatique. Curseur respecte robots.txt, attend 5 secondes entre deux pages, et s'arrête en cas de refus." });
    type.addEventListener("change", () => {
      const api_ = type.value === "api";
      url.hidden = chemin.hidden = !api_;
      lignes.placeholder = api_ ? "Une référence (SKU) par ligne" : "Une ligne par produit : SKU ; adresse de la page";
      aideLegale.textContent = api_ ? "Clé d'API : écrivez ${NOM_VARIABLE} dans l'en-tête et définissez cette variable d'environnement avant de lancer Curseur. La clé n'est jamais enregistrée." : "⚠ Vérifiez les conditions d'utilisation du site : beaucoup interdisent la collecte automatique. Curseur respecte robots.txt, attend 5 secondes entre deux pages, et s'arrête en cas de refus.";
    });
    const formulaire = h("form", { onsubmit: async e => {
      e.preventDefault();
      const entrees = lignes.value.split("\n").map(l => l.trim()).filter(Boolean);
      const config = type.value === "scraping"
        ? { concurrent: nom.value, pages: entrees.map(l => { const [sku, adresse] = l.split(";").map(x => x.trim()); return { sku, url: adresse }; }) }
        : { concurrent: nom.value, url: url.value, chemin_prix: chemin.value, skus: entrees };
      await api("POST", "/api/sources", { type: type.value, nom: nom.value, config });
      notifier("Source ajoutée."); afficher();
    } },
      h("div", { classe: "rangee" }, type, nom), url, chemin, lignes, aideLegale,
      h("button", { type: "submit", classe: "bouton discret", texte: "Ajouter la source" }));
    return h("div", { classe: "carte" },
      sources.length ? h("ul", {}, sources.map(src => h("li", {}, `${src.nom} (${src.type === "api" ? "API" : "pages web"}, ${(src.config.pages || src.config.skus || []).length} produit(s)) `,
        h("button", { type: "button", classe: "bouton discret petit", texte: "Retirer", onclick: async () => { await api("POST", `/api/sources/${src.id}/supprimer`); afficher(); } }))))
        : h("p", { classe: "aide", texte: "Aucune source automatique. Vous pouvez aussi importer un fichier de prix ci-dessus." }),
      sources.length ? h("button", { type: "button", classe: "bouton", texte: "Collecter maintenant",
        onclick: async e => { e.target.disabled = true; e.target.textContent = "Collecte en cours…";
          const r = await api("POST", "/api/collecter").finally(() => { e.target.disabled = false; e.target.textContent = "Collecter maintenant"; });
          notifier(`${r.trouves} prix trouvé(s)${r.erreurs.length ? `, ${r.erreurs.length} problème(s)` : ""}.`, !!r.erreurs.length && !r.trouves); } }) : null,
      h("details", {}, h("summary", { texte: "Ajouter une source" }), formulaire));
  }

  // ---------------------------------------------------------------- réglages
  async function pageReglages() {
    const p = await api("GET", "/api/parametres");
    const pourcent = (cle, etiquette, aide, min, max) => h("div", { classe: "champ" },
      h("label", { for: cle, texte: etiquette }),
      h("div", { classe: "rangee" }, h("input", { type: "number", id: cle, name: cle, min, max, step: 1, value: Math.round(p[cle] * 100) }), "%"),
      h("p", { classe: "aide", texte: aide }));
    const jours = (cle, etiquette, aide) => h("div", { classe: "champ" }, h("label", { for: cle, texte: etiquette }),
      h("div", { classe: "rangee" }, h("input", { type: "number", id: cle, name: cle, min: 1, max: 365, value: p[cle] }), "jours"), h("p", { classe: "aide", texte: aide }));
    const choix = (cle, etiquette, options, aide) => h("div", { classe: "champ" }, h("label", { for: cle, texte: etiquette }),
      h("select", { id: cle, name: cle }, options.map(([v, t]) => { const o = h("option", { value: v, texte: t }); o.selected = p[cle] === v; return o; })),
      h("p", { classe: "aide", texte: aide }));
    const caseACocher = (cle, etiquette, aide) => { const c = h("input", { type: "checkbox", id: cle, name: cle }); c.checked = p[cle];
      return h("div", { classe: "champ" }, h("label", {}, c, " ", etiquette), h("p", { classe: "aide", texte: aide })); };

    const formulaire = h("form", { onsubmit: async e => {
      e.preventDefault();
      const f = e.target, valeurs = {};
      for (const cle of ["marge_min", "variation_max", "changement_min", "seuil_alerte_concurrent", "seuil_ecart_concurrent",
                         "ecart_max_canaux", "changement_min_magasin"]) valeurs[cle] = Number(f[cle].value) / 100;
      for (const cle of ["jours_couverture_rupture", "jours_couverture_surstock"]) valeurs[cle] = Number(f[cle].value);
      for (const cle of ["objectif", "arrondi"]) valeurs[cle] = f[cle].value;
      for (const cle of ["rester_dans_fourchette", "mode_auto", "exploration"]) valeurs[cle] = f[cle].checked;
      if (valeurs.mode_auto && !p.mode_auto && !confirm(T("En mode automatique, Curseur modifie les prix seul, dans vos garde-fous. Vous devrez toujours exporter les prix vers votre boutique. Activer ?"))) return;
      await api("POST", "/api/parametres", valeurs); notifier("Réglages enregistrés.");
    } },
      h("div", { classe: "carte" }, h("h2", { texte: "Garde-fous" }),
        pourcent("marge_min", "Marge minimale sur le coût", "Aucun prix conseillé ne descendra sous coût × (1 + cette marge). 25 % : un produit qui coûte 10 € ne sera jamais vendu moins de 12,50 €.", 0, 500),
        pourcent("variation_max", "Variation maximale par changement", "Évite les changements brutaux qui surprennent vos clients.", 1, 50),
        pourcent("changement_min", "Changement minimal", "En dessous, on ne touche pas au prix.", 0, 20),
        caseACocher("rester_dans_fourchette", "Rester dans la fourchette du marché", "Le prix conseillé reste dans la zone de prix de la majorité de vos concurrents.")),
      h("div", { classe: "carte" }, h("h2", { texte: "Stratégie" }),
        choix("objectif", "Objectif", [["marge", "Maximiser la marge"], ["chiffre_affaires", "Maximiser le chiffre d'affaires"]], "La marge est l'objectif le plus sain pour la plupart des boutiques."),
        choix("arrondi", "Format des prix", [["99", "19,99 € (et 4,49 / 4,99 sous 10 €)"], ["90", "19,90 €"], ["aucun", "Au centime près"]], "Les prix « ronds » rassurent et se retiennent mieux."),
        caseACocher("mode_auto", "Mode automatique", "Applique seul les prix conseillés (confiance moyenne ou bonne), toutes les 30 minutes. Recommandé seulement après quelques semaines d'essai en mode manuel.")),
      h("div", { classe: "carte" }, h("h2", { texte: "Magasins et site" }),
        pourcent("ecart_max_canaux", "Écart maximal entre un magasin et le site", "Un client qui compare ne doit pas voir de grand écart entre le prix en ligne et le prix en rayon.", 0, 50),
        pourcent("changement_min_magasin", "Changement minimal en magasin", "Changer une étiquette papier prend du temps : en dessous de ce seuil, on ne touche pas au prix en rayon.", 0, 20),
        caseACocher("exploration", "Mode exploration (apprentissage accéléré)", "Le modèle teste parfois des prix légèrement différents, toujours dans vos garde-fous, pour apprendre plus vite la sensibilité au prix de chaque produit.")),
      h("div", { classe: "carte" }, h("h2", { texte: "Alertes" }),
        pourcent("seuil_alerte_concurrent", "Variation de prix d'un concurrent", "Alerte quand un concurrent bouge son prix d'au moins ce pourcentage.", 1, 100),
        pourcent("seuil_ecart_concurrent", "Écart avec un concurrent moins cher", "Alerte quand un concurrent est moins cher que vous d'au moins ce pourcentage.", 1, 100),
        jours("jours_couverture_rupture", "Seuil de rupture", "Alerte quand le stock couvre moins de ce nombre de jours de ventes."),
        jours("jours_couverture_surstock", "Seuil de surstock", "Au-delà, Curseur ne conseille plus de hausse.")),
      h("button", { type: "submit", classe: "bouton", texte: "Enregistrer les réglages" }));
    remplir(main, ...titre("Réglages", "Vous gardez la main : Curseur ne sort jamais de ces règles."), formulaire, await blocIntegration());
  }

  async function blocIntegration() {
    const cles = await api("GET", "/api/integration/cles");
    const nom = h("input", { type: "text", placeholder: "Nom de la clé (ex. Caisse centrale)", "aria-label": "Nom de la clé" });
    const affichage = h("div");
    return h("div", { classe: "carte" }, h("h2", { texte: "Intégration avec vos systèmes" }),
      h("p", { classe: "aide", texte: "Votre ERP, votre caisse ou votre logiciel de stock peuvent envoyer ventes et stocks à Curseur, et lire les prix, par l'API /api/v1 (en-tête « Authorization: Bearer <clé> »)." }),
      cles.length ? h("ul", {}, cles.map(c => h("li", {}, `${c.nom} (créée le ${dateFr(c.creee)}) `,
        h("button", { type: "button", classe: "bouton discret petit", texte: "Révoquer", onclick: async () => { await api("POST", `/api/integration/cles/${c.id}/supprimer`); afficher(); } }))))
        : h("p", { classe: "aide", texte: "Aucune clé d'intégration." }),
      h("div", { classe: "rangee" }, nom, h("button", { type: "button", classe: "bouton discret", texte: "Créer une clé",
        onclick: async () => { const r = await api("POST", "/api/integration/cles", { nom: nom.value });
          remplir(affichage, h("p", {}, h("strong", { texte: "Clé : " }), h("code", { texte: r.cle })), h("p", { classe: "aide", texte: r.avertissement })); } })),
      affichage,
      h("details", {}, h("summary", { texte: "Exemples d'appels" }), h("pre", { texte:
        "POST /api/v1/ventes   {\"ventes\": [{\"sku\": \"CAF-ETH-250\", \"date\": \"2026-11-20\", \"quantite\": 3, \"prix_unitaire\": 9.9, \"canal\": \"lyon\"}]}\n" +
        "POST /api/v1/stocks   {\"stocks\": [{\"sku\": \"CAF-ETH-250\", \"stock\": 42}]}\n" +
        "GET  /api/v1/prix?canal=lyon\nGET  /api/v1/recommandations?canal=web" })));
  }

  // ---------------------------------------------------------------- canaux
  async function pageCanaux() {
    const ouvrirFiche = code => window.open(`/etiquettes/${encodeURIComponent(code)}.html?jeton=${encodeURIComponent(JETON)}`, "_blank", "noopener");
    const fichierEEG = code => { location.href = `/api/canaux/${encodeURIComponent(code)}/etiquettes.csv?jeton=${encodeURIComponent(JETON)}`; };
    const nom = h("input", { type: "text", id: "c-nom", placeholder: "Magasin Nantes centre", required: true });
    const zone = h("input", { type: "text", id: "c-zone", placeholder: "Ouest" });
    const type = h("select", { id: "c-type" }, h("option", { value: "magasin", texte: "Magasin" }), h("option", { value: "en_ligne", texte: "Canal en ligne (marketplace…)" }));
    const cadence = h("input", { type: "number", id: "c-cadence", min: 0, max: 90, value: 7 });
    const code = n => n.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40);
    remplir(main, ...titre("Canaux de vente", "Votre site et vos magasins. Le prix en ligne sert de référence ; chaque magasin peut s'en écarter dans la limite fixée dans Réglages."),
      h("div", { classe: "carte defile" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", { texte: "Canal" }), h("th", { texte: "Zone" }), h("th", { texte: "Étiquettes" }), h("th", { classe: "n", texte: "CA 7 jours" }), h("th", { texte: "" }))),
        h("tbody", {}, listeCanaux.map(c => h("tr", { classe: c.actif ? "" : "lue" },
          h("td", {}, `${c.type === "magasin" ? "🏬" : "🌐"} `, h("span", { classe: "nom-produit", texte: c.nom }), h("span", { classe: "sku", texte: c.code })),
          h("td", { texte: c.zone || "—" }),
          h("td", { texte: c.type !== "magasin" ? "—" : c.frequence_etiquettes ? `papier, tous les ${c.frequence_etiquettes} j max.` : "électroniques" }),
          h("td", { classe: "n", texte: euros(c.ca_7j) }),
          h("td", {}, c.type === "magasin" && c.actif ? h("div", { classe: "rangee" },
            h("button", { type: "button", classe: "bouton discret petit", texte: "Étiquettes à changer", onclick: e => { e.stopPropagation(); ouvrirFiche(c.code); } }),
            h("button", { type: "button", classe: "bouton discret petit", texte: "Fichier étiquettes électroniques", onclick: e => { e.stopPropagation(); fichierEEG(c.code); } }),
            h("button", { type: "button", classe: "bouton discret petit", texte: "Désactiver", onclick: async e => { e.stopPropagation(); if (confirm(T(`Désactiver « ${c.nom} » ?`))) { await api("POST", `/api/canaux/${c.code}/desactiver`); afficher(); } } }))
            : null)))))),
      h("div", { classe: "carte" }, h("h2", { texte: "Ajouter un magasin ou un canal" }),
        h("form", { onsubmit: async e => { e.preventDefault();
          await api("POST", "/api/canaux", { code: code(nom.value), nom: nom.value, type: type.value, zone: zone.value, frequence_etiquettes: Number(cadence.value) });
          notifier("Canal ajouté. Ses ventes arriveront avec vos imports de caisse ou par l'API."); afficher(); } },
          h("div", { classe: "grille g4" },
            h("div", { classe: "champ" }, h("label", { for: "c-nom", texte: "Nom" }), nom),
            h("div", { classe: "champ" }, h("label", { for: "c-type", texte: "Type" }), type),
            h("div", { classe: "champ" }, h("label", { for: "c-zone", texte: "Zone (facultatif)" }), zone),
            h("div", { classe: "champ" }, h("label", { for: "c-cadence", texte: "Jours min. entre deux changements d'étiquette" }), cadence,
              h("p", { classe: "aide", texte: "0 si le magasin a des étiquettes électroniques." }))),
          h("button", { type: "submit", classe: "bouton", texte: "Ajouter" }))),
      h("p", { classe: "aide", texte: "Les exports de caisse (date, magasin, code article ou EAN, quantité, prix unitaire) s'importent dans Données : un magasin inconnu est créé automatiquement." }));
  }

  // ---------------------------------------------------------------- avis
  const dialogue = document.getElementById("dialogue-avis");
  document.getElementById("ouvrir-avis").addEventListener("click", () => dialogue.showModal());
  document.getElementById("annuler-avis").addEventListener("click", () => dialogue.close());
  document.getElementById("formulaire-avis").addEventListener("submit", async e => {
    e.preventDefault();
    const note = e.target.note.value ? Number(e.target.note.value) : null;
    await api("POST", "/api/retours", { page: pageCourante, note, commentaire: document.getElementById("commentaire-avis").value });
    dialogue.close(); e.target.reset(); notifier("Merci pour votre retour !");
  });

  afficher();
})();
