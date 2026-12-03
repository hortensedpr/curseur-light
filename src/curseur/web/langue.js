/* Curseur : choix de la langue de l'interface (français ou anglais).
   Le code écrit en français ; en anglais, ce fichier traduit le texte affiché au fil de l'eau,
   y compris les phrases calculées par le serveur (raisons, alertes, rapports). Les noms de
   produits, de magasins et de concurrents ne sont jamais traduits : ce sont vos données. */
"use strict";

const LANGUE = (() => {
  try {
    const q = new URLSearchParams(location.search).get("lang");
    if (q === "fr" || q === "en") { localStorage.setItem("curseur-langue", q); return q; }
    const s = localStorage.getItem("curseur-langue");
    if (s === "fr" || s === "en") return s;
  } catch (e) { /* stockage indisponible */ }
  const meta = document.querySelector('meta[name="curseur-langue"]');
  if (meta && (meta.content === "fr" || meta.content === "en")) return meta.content;
  return (navigator.language || "fr").toLowerCase().startsWith("fr") ? "fr" : "en";
})();
const LOC = LANGUE === "en" ? "en-GB" : "fr-FR";
const dec = x => (LANGUE === "en" ? String(x) : String(x).replace(".", ","));
document.documentElement.lang = LANGUE;

// ---------- nombres et dates écrits par le serveur, à la française ----------
const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
function entierEn(s) { return s.replace(/[\s  ]/g, "").replace(/\B(?=(\d{3})+(?!\d))/g, "\u0001"); }
// « 1 234,50 € » → « €1,234.50 », « 12,5 % » → « 12.5% », « 3 décembre 2026 » → « 3 December 2026 »
function enAnglais(s) {
  if (LANGUE !== "en" || !s) return s;
  return String(s)
    .replace(/([+\-−]?)(\d{1,3}(?:[\s  ]\d{3})+|\d+)(?:,(\d+))?[\s  ]?€/g, (_, sg, ent, d) => `${sg}€${entierEn(ent)}${d ? "." + d : ""}`)
    .replace(/(\d{1,3}(?:[\s  ]\d{3})+|\d+)(?:,(\d+))?[\s  ]?%/g, (_, ent, d) => `${entierEn(ent)}${d ? "." + d : ""}%`)
    .replace(/(\d),(\d{1,2})(?!\d)/g, "$1.$2") // virgule décimale (« 16,316.72 », déjà en anglais, reste intact)
    .replace(/(\d)[   ](\d{3})(?!\d)/g, "$1\u0001$2")
    .replace(new RegExp(`(\\d{1,2}) (${MOIS.join("|")})`, "g"), (_, j, m) => `${j} ${MONTHS[MOIS.indexOf(m)]}`)
    .replace(/\u0001/g, ",");
}
const n = enAnglais;

const EN = {
  // en-tête, navigation, avis
  "Aller au contenu": "Skip to content", "Navigation principale": "Main navigation", "Curseur · pricing dynamique": "Curseur · dynamic pricing",
  "Accueil": "Home", "Promotions": "Promotions", "Canaux": "Channels", "Alertes": "Alerts", "Rapports": "Reports", "Données": "Data", "Réglages": "Settings",
  "Donner mon avis": "Give feedback", "Votre avis compte": "Your feedback matters",
  "Qu'avez-vous pensé de cet écran ? Votre réponse reste sur votre ordinateur, dans l'export des retours.": "What did you think of this screen? Your answer stays on your computer, in the feedback export.",
  "Facilité d'utilisation": "Ease of use", "Un commentaire, une difficulté, une idée ?": "A comment, a difficulty, an idea?",
  "Annuler": "Cancel", "Envoyer": "Send", "Merci pour votre retour !": "Thanks for your feedback!", "Langue / Language": "Language / Langue",
  "Chargement…": "Loading…", "Impossible d'afficher cette page pour le moment.": "This page can't be displayed right now.",
  "Curseur ne répond plus. Vérifiez que l'application est toujours lancée.": "Curseur is not responding. Check that the app is still running.",
  "Une erreur est survenue.": "Something went wrong.",
  // accueil
  "Bonjour 👋": "Hello 👋", "Chiffre d'affaires": "Revenue", "Marge brute": "Gross margin", "Unités vendues": "Units sold", "Gain possible": "Possible gain",
  "Ce qui demande votre attention": "What needs your attention", "Rien d'urgent. Tout est sous contrôle ✓": "Nothing urgent. Everything is under control ✓",
  "Meilleures opportunités de prix": "Best price opportunities",
  "Les changements qui rapportent le plus de marge, selon vos ventes et vos concurrents.": "The changes that earn the most margin, based on your sales and your competitors.",
  "Vos prix sont déjà bien placés.": "Your prices are already well placed.", "Voir tous les prix conseillés →": "See all recommended prices →",
  "Mode automatique actif : les prix conseillés avec une confiance moyenne ou bonne sont appliqués toutes les 30 minutes, sur tous les canaux.": "Automatic mode on: recommended prices with medium or good confidence are applied every 30 minutes, on every channel.",
  "Qualité des prévisions": "Forecast quality", "Calcul en cours…": "Calculating…",
  "Il faut au moins 8 semaines de ventes pour mesurer la qualité des prévisions.": "At least 8 weeks of sales are needed to measure forecast quality.",
  "Erreur du modèle": "Model error", "Méthode naïve": "Naive method",
  "Bienvenue dans Curseur": "Welcome to Curseur", "Des prix justes, au bon moment, sans tableur ni jargon.": "Fair prices, at the right time, without spreadsheets or jargon.",
  "Importez votre catalogue (export Shopify, WooCommerce ou CSV).": "Import your catalogue (Shopify, WooCommerce or CSV export).",
  "Importez votre historique de ventes : plus il est long, plus les conseils sont précis.": "Import your sales history: the longer it is, the more precise the advice.",
  "Ajoutez les prix de vos concurrents (fichier, page web ou API).": "Add your competitors' prices (file, web page or API).",
  "Consultez les prix conseillés, appliquez-les, exportez-les vers votre boutique.": "Review the recommended prices, apply them, export them to your store.",
  "Importer mes données": "Import my data", "Essayer avec une boutique de démo": "Try a demo store", "Boutique de démo chargée (données fictives).": "Demo store loaded (sample data).",
  // prix
  "Appliquer la sélection": "Apply selection", "Aucun changement conseillé pour l'instant : vos prix sont bien placés.": "No change recommended for now: your prices are well placed.",
  "Aucun produit ne correspond.": "No product matches.", "Prix conseillés": "Recommended prices", "Canal": "Channel", "Canal de vente": "Sales channel", "Canal :": "Channel:",
  "Étiquettes électroniques : les prix peuvent changer à tout moment.": "Electronic labels: prices can change at any time.",
  "Rechercher un produit…": "Search for a product…", "Rechercher un produit": "Search for a product", "Seulement les changements conseillés": "Only recommended changes",
  "Tout sélectionner": "Select all", "Produit": "Product", "Prix actuel": "Current price", "Prix conseillé": "Recommended price", "Marge": "Margin", "Marché": "Market",
  "Gain / semaine": "Gain / week", "Confiance": "Confidence",
  "Les prix conseillés respectent toujours vos réglages : marge minimale, variation maximale, fourchette du marché. « Gain / semaine » est une estimation, fondée sur vos ventes passées.": "Recommended prices always respect your settings: minimum margin, maximum change, market range. “Gain / week” is an estimate based on your past sales.",
  "inchangé": "unchanged", "moins cher que le marché": "cheaper than the market", "dans le marché": "in line with the market", "plus cher que le marché": "more expensive than the market",
  "faible": "low", "moyenne": "medium", "bonne": "good", "urgent": "urgent", "attention": "warning", "info": "info",
  // panneau produit
  "Fermer ✕": "Close ✕", "Pourquoi ?": "Why?", "Prix mis à jour.": "Price updated.", "Fixer un autre prix…": "Set another price…", "Simuler une promo": "Simulate a promotion",
  "Prix par canal": "Price by channel", "Actuel": "Current", "Conseillé": "Recommended", "Ventes/j": "Sales/day", "Réf. promo 30 j": "Promo ref. 30 d",
  "« Réf. promo 30 j » : prix le plus bas des 30 derniers jours, à afficher avec toute annonce de réduction (art. L112-1-1 du Code de la consommation).": "“Promo ref. 30 d”: lowest price of the last 30 days, to display with any discount announcement (art. L112-1-1 of the French Consumer Code).",
  "Ce que le modèle a appris (ce canal)": "What the model learned (this channel)", "Sensibilité au prix": "Price sensitivity", "Tendance à prix constant": "Trend at constant price",
  "Effet du samedi / dimanche": "Saturday / Sunday effect", "Jours observés": "Days observed", "Fourchette du marché": "Market range",
  "Aucun prix concurrent récent. Ajoutez-en dans la page Données.": "No recent competitor price. Add some on the Data page.",
  "Demande": "Demand", "Ventes par jour": "Sales per day", "Tendance sur 28 jours": "28-day trend", "Stock restant": "Stock left", "Promos passées": "Past promotions",
  "Réglages de ce produit": "Settings for this product", "Coût de revient (€)": "Unit cost (€)", "Indispensable pour calculer la marge.": "Needed to calculate the margin.",
  "Prix minimum (€)": "Minimum price (€)", "Facultatif : jamais en dessous.": "Optional: never below.", "Prix maximum (€)": "Maximum price (€)",
  "Facultatif : jamais au-dessus.": "Optional: never above.", "Stock": "Stock", "Enregistrer": "Save", "Réglages du produit enregistrés.": "Product settings saved.",
  "Pas encore de ventes enregistrées.": "No sales recorded yet.", "Unités vendues par jour": "Units sold per day", "unités vendues / jour": "units sold / day",
  "jours de promo": "promo days", "Prix payé et prix des concurrents": "Price paid and competitor prices", "votre prix payé": "your price paid",
  "concurrents (pointillés)": "competitors (dotted)",
  "produit": "product", "catégorie": "category", "défaut": "default", "modèle appris": "learned model",
  "Aucun prix concurrent récent : recommandation basée sur vos seules ventes.": "No recent competitor price: recommendation based on your sales only.",
  "Le prix actuel est déjà proche de l'optimum : pas de changement conseillé.": "The current price is already close to the optimum: no change recommended.",
  // promotions
  "Importez d'abord vos produits.": "Import your products first.", "Remise :": "Discount:", "Durée (jours)": "Duration (days)",
  "Le calcul utilise l'effet réel de vos promotions passées quand il existe, sinon la sensibilité au prix du produit. Il tient aussi compte de votre stock.": "The calculation uses the actual effect of your past promotions when available, otherwise the product's price sensitivity. It also takes your stock into account.",
  "Simulateur de promotion": "Promotion simulator", "Avant de lancer une remise, vérifiez qu'elle rapporte plus qu'elle ne coûte.": "Before launching a discount, check that it earns more than it costs.",
  "✓ Promo rentable": "✓ Profitable promotion", "≈ Promo neutre": "≈ Break-even promotion", "✗ Promo à éviter": "✗ Promotion to avoid", "? Coût manquant": "? Missing cost",
  "Sans promo": "Without promotion", "Prix": "Price",
  "Renseignez le coût du produit pour savoir si la promo est rentable.": "Enter the product's cost to know whether the promotion is profitable.",
  "💡 Meilleure remise pour ce produit sur cette durée :": "💡 Best discount for this product over this period:",
  "Aucune remise entre 5 et 40 % n'est rentable pour ce produit sur cette durée.": "No discount between 5 and 40% is profitable for this product over this period.",
  "Planifier plusieurs promos": "Plan several promotions",
  "Avec votre budget de remise, quelles promos lancer en même temps ? Curseur cherche la combinaison qui rapporte le plus de marge, en tenant compte des produits proches qui se prennent des clients.": "With your discount budget, which promotions should run at the same time? Curseur looks for the combination that earns the most margin, accounting for similar products that take customers from each other.",
  "Budget de remise (€)": "Discount budget (€)", "La marge que vous acceptez d'abandonner en remises sur toute la période.": "The margin you accept to give up in discounts over the whole period.",
  "Remise (%)": "Discount (%)", "Cannibalisation :": "Cannibalisation:",
  "Part du gain perdue quand deux produits de la même catégorie sont en promo ensemble. 25 % est une hypothèse prudente : baissez-la si vos produits d'une même catégorie sont peu interchangeables.": "Share of the gain lost when two products from the same category are on promotion together. 25% is a cautious assumption: lower it if products in the same category are hardly interchangeable.",
  "Aucune promo à lancer": "No promotion to run", "Gain": "Gain", "Remise accordée": "Discount given", "Prix promo": "Promo price",
  "Aucune promo n'est rentable avec ces réglages. Essayez une remise plus faible ou une durée différente.": "No promotion is profitable with these settings. Try a smaller discount or a different duration.",
  "Le budget ne permet aucune des promos rentables. Augmentez-le ou baissez la remise.": "The budget doesn't cover any of the profitable promotions. Increase it or lower the discount.",
  "⚖ Annoncez chaque réduction par rapport au prix le plus bas des 30 derniers jours (art. L112-1-1). Les prix de référence sont dans le simulateur ci-dessus.": "⚖ Announce each discount against the lowest price of the last 30 days (art. L112-1-1). Reference prices are in the simulator above.",
  "Et avec un autre budget ?": "What about another budget?", "Budget": "Budget", "Gain de marge": "Margin gain", "Promos": "Promotions", "Gain par euro de remise": "Gain per euro of discount",
  "coût d'achat inconnu": "unknown purchase cost", "la promo ferait perdre de la marge": "the promotion would lose margin",
  "le prix a été aussi bas ces 30 derniers jours : la réduction ne pourrait pas être annoncée": "the price was this low in the last 30 days: the discount couldn't be advertised",
  // alertes
  "Curseur vérifie toutes les 30 minutes les mouvements des concurrents, vos marges, vos stocks et la demande.": "Every 30 minutes, Curseur checks competitor moves, your margins, your stock and demand.",
  "Vérifier maintenant": "Check now", "Les seuils se règlent dans la page Réglages.": "Thresholds are set on the Settings page.",
  "Aucune alerte pour le moment.": "No alerts for now.", "Voir": "View", "Marquer comme lue": "Mark as read",
  // rapports
  "Rapports hebdomadaires": "Weekly reports",
  "Une page imprimable : chiffres de la semaine, effet de vos changements de prix, alertes et trois actions à mener.": "A printable page: the week's figures, the effect of your price changes, alerts and three actions to take.",
  "Générer le rapport de la semaine": "Generate this week's report", "Rapport prêt.": "Report ready.", "Rapports enregistrés": "Saved reports",
  "Aucun rapport pour l'instant.": "No reports yet.",
  "Astuce : pour recevoir le rapport automatiquement chaque lundi, programmez la commande « curseur rapport » (voir le guide).": "Tip: to get the report automatically every Monday, schedule the “curseur rapport” command (see the guide).",
  // données
  "Vos données": "Your data", "Tout reste sur cet ordinateur. Rien n'est envoyé à Curseur ni à un tiers.": "Everything stays on this computer. Nothing is sent to Curseur or any third party.",
  "1. Importer": "1. Import", "Catalogue": "Catalogue",
  "Export produits Shopify ou WooCommerce, ou CSV : sku, nom, categorie, cout, prix, stock.": "Shopify or WooCommerce product export, or CSV with these columns: sku, nom, categorie, cout, prix, stock.",
  "Historique de ventes": "Sales history",
  "Export des commandes Shopify ou WooCommerce, ou CSV : date, sku, quantite, prix_unitaire, promo. Les données de vos clients (noms, e-mails…) sont ignorées.": "Shopify or WooCommerce order export, or CSV with these columns: date, sku, quantite, prix_unitaire, promo. Your customers' data (names, emails…) is ignored.",
  "Prix concurrents": "Competitor prices",
  "CSV : concurrent, sku, prix, date. Relevés manuels ou export d'un outil de veille.": "CSV with these columns: concurrent, sku, prix, date. Manual price checks or an export from a price-monitoring tool.",
  "Choisir un fichier": "Choose a file", "ou glissez-le ici": "or drop it here", "Fichier trop volumineux (20 Mo maximum).": "File too large (20 MB maximum).",
  "Import terminé.": "Import complete.", "2. Exporter vos nouveaux prix vers la boutique": "2. Export your new prices to your store",
  "Fichier Shopify": "Shopify file", "Fichier WooCommerce": "WooCommerce file", "CSV simple": "Simple CSV",
  "Puis importez ce fichier dans votre back-office (Shopify : Produits › Importer, en cochant « Remplacer les produits existants »).": "Then import this file in your back office (Shopify: Products › Import, ticking “Overwrite existing products”).",
  "3. Collecte automatique des prix concurrents": "3. Automatic collection of competitor prices", "4. Vos retours de test": "4. Your test feedback",
  "Télécharger les avis enregistrés": "Download saved feedback", "Zone sensible": "Danger zone",
  "Effacer toutes les données de Curseur sur cet ordinateur (produits, ventes, prix, rapports).": "Delete all Curseur data on this computer (products, sales, prices, reports).",
  "Tout effacer": "Delete everything", "Cette action est définitive. Tapez SUPPRIMER pour confirmer :": "This cannot be undone. Type SUPPRIMER to confirm:",
  "Toutes les données ont été effacées.": "All data has been deleted.",
  "Pages produits d'un site concurrent": "Product pages on a competitor's site", "API d'un service de veille prix": "A price-monitoring service's API",
  "Nom du concurrent": "Competitor name", "Une ligne par produit : SKU ; adresse de la page": "One line per product: SKU ; page address",
  "Une ligne par produit : SKU ; adresse de la page CAF-ETH-250 ; https://exemple-concurrent.fr/produits/ethiopie": "One line per product: SKU ; page address\nCAF-ETH-250 ; https://competitor-example.com/products/ethiopia",
  "Une référence (SKU) par ligne": "One reference (SKU) per line", "Chemin du prix, ex. data.price": "Price path, e.g. data.price",
  "⚠ Vérifiez les conditions d'utilisation du site : beaucoup interdisent la collecte automatique. Curseur respecte robots.txt, attend 5 secondes entre deux pages, et s'arrête en cas de refus.": "⚠ Check the site's terms of use: many forbid automated collection. Curseur respects robots.txt, waits 5 seconds between pages, and stops if refused.",
  "Clé d'API : écrivez ${NOM_VARIABLE} dans l'en-tête et définissez cette variable d'environnement avant de lancer Curseur. La clé n'est jamais enregistrée.": "API key: write ${VARIABLE_NAME} in the header and set that environment variable before starting Curseur. The key is never saved.",
  "Source ajoutée.": "Source added.", "Ajouter la source": "Add the source", "Retirer": "Remove",
  "Aucune source automatique. Vous pouvez aussi importer un fichier de prix ci-dessus.": "No automatic source. You can also import a price file above.",
  "Collecter maintenant": "Collect now", "Collecte en cours…": "Collecting…", "Ajouter une source": "Add a source",
  "Shopify (commandes)": "Shopify (orders)", "WooCommerce (commandes)": "WooCommerce (orders)", "Export de caisse": "Till export", "Relevés concurrents": "Competitor price checks",
  "prix manquant ou nul": "missing or zero price", "quantité ou prix manquant": "missing quantity or price", "ligne incomplète": "incomplete row",
  // réglages
  "Vous gardez la main : Curseur ne sort jamais de ces règles.": "You stay in control: Curseur never goes outside these rules.",
  "Garde-fous": "Guardrails", "Marge minimale sur le coût": "Minimum margin over cost",
  "Aucun prix conseillé ne descendra sous coût × (1 + cette marge). 25 % : un produit qui coûte 10 € ne sera jamais vendu moins de 12,50 €.": "No recommended price will go below cost × (1 + this margin). 25%: a product that costs €10 will never sell for less than €12.50.",
  "Variation maximale par changement": "Maximum change per update", "Évite les changements brutaux qui surprennent vos clients.": "Avoids sudden changes that surprise your customers.",
  "Changement minimal": "Minimum change", "En dessous, on ne touche pas au prix.": "Below this, the price is left alone.",
  "Rester dans la fourchette du marché": "Stay within the market range",
  "Le prix conseillé reste dans la zone de prix de la majorité de vos concurrents.": "The recommended price stays within the price zone of most of your competitors.",
  "Stratégie": "Strategy", "Objectif": "Goal", "Maximiser la marge": "Maximise margin", "Maximiser le chiffre d'affaires": "Maximise revenue",
  "La marge est l'objectif le plus sain pour la plupart des boutiques.": "Margin is the healthiest goal for most stores.",
  "Format des prix": "Price format", "19,99 € (et 4,49 / 4,99 sous 10 €)": "€19.99 (and 4.49 / 4.99 under €10)", "19,90 €": "€19.90", "Au centime près": "To the cent",
  "Les prix « ronds » rassurent et se retiennent mieux.": "“Round” prices reassure and are easier to remember.", "Mode automatique": "Automatic mode",
  "Applique seul les prix conseillés (confiance moyenne ou bonne), toutes les 30 minutes. Recommandé seulement après quelques semaines d'essai en mode manuel.": "Applies recommended prices (medium or good confidence) on its own, every 30 minutes. Recommended only after a few weeks of trying manual mode.",
  "Magasins et site": "Stores and website", "Écart maximal entre un magasin et le site": "Maximum gap between a store and the website",
  "Un client qui compare ne doit pas voir de grand écart entre le prix en ligne et le prix en rayon.": "A customer who compares shouldn't see a big gap between the online price and the shelf price.",
  "Changement minimal en magasin": "Minimum change in store",
  "Changer une étiquette papier prend du temps : en dessous de ce seuil, on ne touche pas au prix en rayon.": "Changing a paper label takes time: below this threshold, the shelf price is left alone.",
  "Mode exploration (apprentissage accéléré)": "Exploration mode (faster learning)",
  "Le modèle teste parfois des prix légèrement différents, toujours dans vos garde-fous, pour apprendre plus vite la sensibilité au prix de chaque produit.": "The model sometimes tests slightly different prices, always within your guardrails, to learn each product's price sensitivity faster.",
  "Variation de prix d'un concurrent": "Competitor price change", "Alerte quand un concurrent bouge son prix d'au moins ce pourcentage.": "Alert when a competitor changes its price by at least this percentage.",
  "Écart avec un concurrent moins cher": "Gap with a cheaper competitor", "Alerte quand un concurrent est moins cher que vous d'au moins ce pourcentage.": "Alert when a competitor is cheaper than you by at least this percentage.",
  "Seuil de rupture": "Stock-out threshold", "Alerte quand le stock couvre moins de ce nombre de jours de ventes.": "Alert when stock covers fewer than this many days of sales.",
  "Seuil de surstock": "Overstock threshold", "Au-delà, Curseur ne conseille plus de hausse.": "Beyond this, Curseur no longer recommends increases.",
  "jours": "days", "Enregistrer les réglages": "Save settings", "Réglages enregistrés.": "Settings saved.",
  "En mode automatique, Curseur modifie les prix seul, dans vos garde-fous. Vous devrez toujours exporter les prix vers votre boutique. Activer ?": "In automatic mode, Curseur changes prices on its own, within your guardrails. You'll still need to export prices to your store. Turn it on?",
  "Intégration avec vos systèmes": "Integration with your systems",
  "Votre ERP, votre caisse ou votre logiciel de stock peuvent envoyer ventes et stocks à Curseur, et lire les prix, par l'API /api/v1 (en-tête « Authorization: Bearer <clé> »).": "Your ERP, till or stock software can send sales and stock to Curseur, and read prices, through the /api/v1 API (header “Authorization: Bearer <key>”).",
  "Révoquer": "Revoke", "Aucune clé d'intégration.": "No integration key.", "Nom de la clé (ex. Caisse centrale)": "Key name (e.g. Main till)", "Nom de la clé": "Key name",
  "Créer une clé": "Create a key", "Clé :": "Key:", "Copiez cette clé maintenant : elle ne sera plus jamais affichée.": "Copy this key now: it will never be shown again.",
  "Exemples d'appels": "Example calls",
  // canaux
  "Canaux de vente": "Sales channels",
  "Votre site et vos magasins. Le prix en ligne sert de référence ; chaque magasin peut s'en écarter dans la limite fixée dans Réglages.": "Your website and your stores. The online price is the reference; each store can differ from it within the limit set in Settings.",
  "Zone": "Zone", "Étiquettes": "Labels", "électroniques": "electronic", "Étiquettes à changer": "Labels to change", "Fichier étiquettes électroniques": "Electronic labels file",
  "Désactiver": "Deactivate", "Ajouter un magasin ou un canal": "Add a store or a channel", "Nom": "Name", "Type": "Type", "Zone (facultatif)": "Zone (optional)",
  "Jours min. entre deux changements d'étiquette": "Min. days between two label changes", "0 si le magasin a des étiquettes électroniques.": "0 if the store has electronic labels.",
  "Magasin": "Store", "Canal en ligne (marketplace…)": "Online channel (marketplace…)", "Magasin Nantes centre": "Manchester city centre store", "Ouest": "North",
  "Ajouter": "Add", "Canal ajouté. Ses ventes arriveront avec vos imports de caisse ou par l'API.": "Channel added. Its sales will come with your till imports or through the API.",
  "Les exports de caisse (date, magasin, code article ou EAN, quantité, prix unitaire) s'importent dans Données : un magasin inconnu est créé automatiquement.": "Till exports (date, store, item code or EAN, quantity, unit price) are imported on the Data page: an unknown store is created automatically.",
  // rapport hebdomadaire et fiche d'étiquettes
  "À faire cette semaine": "To do this week", "Chiffres clés": "Key figures", "Par canal": "By channel", "Évolution": "Change", "Étiquettes changées": "Labels changed",
  "Chiffre d'affaires par jour, 14 derniers jours": "Revenue per day, last 14 days", "En bleu, la semaine du rapport ; en gris, la semaine précédente.": "In blue, the report week; in grey, the previous week.",
  "Produits qui portent la semaine": "Products driving the week", "Produits en recul": "Products declining", "Aucun recul notable.": "No notable decline.",
  "Variation": "Change", "Effet mesuré": "Measured effect", "trop récent pour mesurer": "too recent to measure",
  "Effet = ventes par jour depuis le changement comparées aux 14 jours d'avant. Mesuré à partir de 7 jours de recul.": "Effect = sales per day since the change compared with the 14 days before. Measured once 7 days have passed.",
  "Face aux concurrents": "Against competitors", "Pas de prix concurrents enregistrés.": "No competitor prices recorded.",
  "Pas encore assez d'historique pour mesurer la qualité des prévisions (8 semaines minimum).": "Not enough history yet to measure forecast quality (8 weeks minimum).",
  "Alertes de la semaine": "This week's alerts", "Aucune alerte cette semaine.": "No alerts this week.",
  "Rien d'urgent : gardez le cap et vérifiez les prix concurrents en milieu de semaine.": "Nothing urgent: stay the course and check competitor prices mid-week.",
  "Ancien prix": "Old price", "Nouveau prix": "New price", "Prix à l'unité de mesure": "Unit price", "Posée": "Done", "Sans rayon": "No aisle",
  "Aucune étiquette à changer sur cette période.": "No labels to change over this period.",
  // messages d'erreur du serveur
  "Hôte non autorisé.": "Host not allowed.", "Session expirée : rechargez la page.": "Session expired: reload the page.",
  "Fichier trop volumineux (20 Mo maximum).": "File too large (20 MB maximum).", "Requête illisible.": "Unreadable request.",
  "Une erreur inattendue est survenue. Réessayez ou rechargez la page.": "An unexpected error occurred. Try again or reload the page.",
  "Le prix minimum doit être inférieur au prix maximum.": "The minimum price must be lower than the maximum price.", "Sélectionnez au moins un produit.": "Select at least one product.",
  "Budget, remise, durée et cannibalisation doivent être des nombres.": "Budget, discount, duration and cannibalisation must be numbers.",
  "Indiquez un budget de remise positif.": "Enter a positive discount budget.",
  "Remise entre 1 et 80 %, durée entre 1 et 90 jours, cannibalisation entre 0 et 90 %.": "Discount between 1 and 80%, duration between 1 and 90 days, cannibalisation between 0 and 90%.",
  "Le fichier est vide.": "The file is empty.", "Type d'import inconnu.": "Unknown import type.", "Importez d'abord vos produits et vos ventes.": "Import your products and sales first.",
  "Configuration invalide.": "Invalid configuration.", "La note va de 1 à 5.": "The rating goes from 1 to 5.", "La démo ne se charge que dans une boutique vide.": "The demo only loads into an empty store.",
  "Tapez SUPPRIMER pour confirmer.": "Type SUPPRIMER to confirm.", "Donnez un nom à la clé (ex. « Caisse centrale »).": "Give the key a name (e.g. “Main till”).",
  "Code de canal invalide : lettres minuscules, chiffres et tirets, 40 caractères au plus.": "Invalid channel code: lowercase letters, digits and hyphens, 40 characters max.",
  "Type de canal inconnu : « en_ligne » ou « magasin ».": "Unknown channel type: “en_ligne” or “magasin”.", "Donnez un nom au canal.": "Give the channel a name.",
  "La cadence d'étiquetage va de 0 (étiquettes électroniques) à 90 jours.": "The labelling interval goes from 0 (electronic labels) to 90 days.",
  "La boutique en ligne ne peut pas être désactivée.": "The online store can't be deactivated.", "Le prix doit être positif.": "The price must be positive.",
  "La marge minimale doit être comprise entre 0 et 500 %.": "The minimum margin must be between 0 and 500%.",
  "La variation maximale doit être comprise entre 1 % et 50 %.": "The maximum change must be between 1% and 50%.",
  "Objectif inconnu : choisissez « marge » ou « chiffre_affaires ».": "Unknown goal: choose “marge” or “chiffre_affaires”.",
  "Arrondi inconnu : « 99 », « 90 » ou « aucun ».": "Unknown rounding: “99”, “90” or “aucun”.", "L'élasticité par défaut doit être négative.": "The default elasticity must be negative.",
  "La remise doit être comprise entre 0 et 90 %.": "The discount must be between 0 and 90%.", "La durée doit être comprise entre 1 et 90 jours.": "The duration must be between 1 and 90 days.",
  "Le budget doit être positif.": "The budget must be positive.", "La cannibalisation doit être comprise entre 0 et 90 %.": "Cannibalisation must be between 0 and 90%.",
  "Format d'export inconnu : shopify, woocommerce ou csv.": "Unknown export format: shopify, woocommerce or csv.",
  "Méthode non autorisée.": "Method not allowed.", "Page introuvable.": "Page not found.", "Rapport introuvable.": "Report not found.", "Magasin introuvable.": "Store not found.",
};

const t = x => traduire(x) ?? n(x);
const F = { forte: "strong", faible: "weak" };
const REGLES = [
  // accueil
  [/^Voici l'essentiel de la semaine pour (.+) \((\d+) derniers jours, au (.+)\)\.$/, (_, b, j, d) => `Here's your week at a glance for ${b} (last ${j} days, as of ${n(d)}).`],
  [/^(.+) vs (\d+) jours précédents$/, (_, v, j) => `${n(v)} vs previous ${j} days`],
  [/^(.+) vs semaine précédente$/, (_, v) => `${n(v)} vs previous week`],
  [/^par semaine avec (\d+) prix conseillés$/, (_, a) => `per week with ${a} recommended prices`],
  [/^Voir les (\d+) alertes$/, (_, a) => `See all ${a} alerts`],
  [/^(.+)\/sem\.$/, (_, a) => `${n(a)}/wk`],
  [/^Par canal \((\d+) derniers jours\)$/, (_, a) => `By channel (last ${a} days)`],
  [/^Erreur sur les ventes hebdomadaires, mesurée sur des semaines que le modèle n'avait pas vues \((.+) unités\)\. Le modèle apprend en continu de chaque vente, sur chaque canal\.$/, (_, a) => `Error on weekly sales, measured on weeks the model had not seen (${n(a)} units). The model keeps learning from every sale, on every channel.`],
  // prix
  [/^Appliquer (\d+) prix$/, (_, a) => `Apply ${a} prices`],
  [/^(\d+) prix mis à jour\. Imprimez la fiche d'étiquettes du magasin \(page Canaux\)\.$/, (_, a) => `${a} prices updated. Print the store's label sheet (Channels page).`],
  [/^(\d+) prix mis à jour\. Pensez à exporter vers votre boutique \(page Données\)\.$/, (_, a) => `${a} prices updated. Remember to export them to your store (Data page).`],
  [/^(\d+) produit\(s\) sur (\d+) gagneraient à changer de prix sur ce canal\. Cliquez sur un produit pour comprendre pourquoi\.$/, (_, a, b) => `${a} of ${b} products would benefit from a price change on this channel. Click a product to see why.`],
  [/^Étiquettes papier : un changement tous les (\d+) jours au plus, et seulement s'il vaut la peine\.$/, (_, a) => `Paper labels: at most one change every ${a} days, and only when it's worth it.`],
  [/^Sélectionner (.+)$/, (_, a) => `Select ${a}`],
  [/^stock : (.+)$/, (_, a) => `stock: ${a}`],
  [/^canal : (.+)$/, (_, a) => `channel: ${a}`],
  // panneau produit
  [/^Détail de (.+)$/, (_, a) => `Details of ${a}`],
  [/^Confiance (bonne|moyenne|faible)\. Marge : (.+?) → (.+?)\.(?: Gain estimé : (.+) par semaine\.)?$/, (_, c, a, b, g) => `${t(c)[0].toUpperCase() + t(c).slice(1)} confidence. Margin: ${n(a)} → ${n(b)}.${g ? ` Estimated gain: ${n(g)} per week.` : ""}`],
  [/^Appliquer (.+)$/, (_, a) => `Apply ${n(a)}`],
  [/^Nouveau prix pour « (.+) » \(en €\) :$/, (_, a) => `New price for “${a}” (in €):`],
  [/^étiquette : (.+)$/, (_, a) => `label: ${n(a)}`],
  [/^(.+) par an$/, (_, a) => `${n(a)} per year`],
  [/^(\d+) \(encore en apprentissage\)$/, (_, a) => `${a} (still learning)`],
  [/^Ventes et prix \((\d+) jours, tous canaux\)$/, (_, a) => `Sales and prices (${a} days, all channels)`],
  [/^environ (.+) jours de ventes$/, (_, a) => `about ${n(a)} day${a === "1" ? "" : "s"} of sales`],
  [/^(.+) \((produit|catégorie|défaut|modèle appris)\) : une hausse de 10 ?% du prix fait baisser les ventes d'environ (\d+) ?%$/, (_, v, s, e) => `${n(v)} (${t(s)}): a 10% price increase lowers sales by about ${e}%`],
  [/^(.+) de ventes en moyenne, à (.+)$/, (_, a, b) => `${n(a)} sales on average, at ${n(b)}`],
  [/^(.+) \((\d+) j\)$/, (_, a, j) => `${n(a)} (${j} d)`],
  [/^(.+) : (\d+) vendu\(s\)( \(promo\))?$/, (_, d, q, p) => `${n(d)}: ${q} sold${p || ""}`],
  // raisons (serveur)
  [/^Écart avec le prix en ligne \((.+)\) supérieur à (.+) : on réaligne, pour qu'un client qui compare ne voie pas d'incohérence\.$/, (_, a, b) => `Gap with the online price (${n(a)}) above ${n(b)}: realigning so a customer who compares sees no inconsistency.`],
  [/^Stock bas \((\d+) jours de ventes\) : pas de baisse, pour éviter la rupture\.$/, (_, a) => `Low stock (${a} days of sales): no decrease, to avoid running out.`],
  [/^Surstock \((\d+) jours de ventes\) : pas de hausse, pour écouler le stock\.$/, (_, a) => `Overstock (${a} days of sales): no increase, to clear the stock.`],
  [/^Votre prix est hors de la fourchette du marché \((.+)\) : on le rapproche, comme le prévoient vos réglages\.$/, (_, a) => `Your price is outside the market range (${n(a)}): moving it closer, as your settings require.`],
  [/^Prix conseillé : (.+), mais l'étiquette de ce magasin a changé récemment\. Prochain changement possible le (.+)\.$/, (_, a, b) => `Recommended price: ${n(a)}, but this store's label changed recently. Next change possible on ${b}.`],
  [/^Prix actuel sous la marge minimale de (.+) sur le coût : il faut remonter\.$/, (_, a) => `Current price below the minimum margin of ${n(a)} over cost: it needs to go up.`],
  [/^Marché : (\d+) concurrent\(s\), médiane (.+), votre prix est (.+) \((.+)\)\.$/, (_, k, m, p, e) => `Market: ${k} competitor(s), median ${n(m)}, your price is ${t(p)} (${n(e)}).`],
  [/^Demande (forte|faible) cette semaine \(×(.+) par rapport à d'habitude\)\.$/, (_, f, v) => `${F[f] === "strong" ? "Strong" : "Weak"} demand this week (×${n(v)} compared with usual).`],
  [/^Modèle appris sur (\d+) jours de ventes \((.+)\) : sensibilité au prix (.+?)\.(?: Mode exploration : on teste l'hypothèse (.+), pour apprendre plus vite \(toujours dans vos garde-fous\)\.)?$/, (_, j, c, s, h) => `Model learned from ${j} days of sales (${c}): price sensitivity ${n(s)}.${h ? ` Exploration mode: testing the hypothesis ${n(h)}, to learn faster (always within your guardrails).` : ""}`],
  [/^Sensibilité au prix \((.+?)\) : une hausse de 10 ?% du prix fait baisser les ventes d'environ (\d+) ?%\.$/, (_, s, e) => `Price sensitivity (${t(s)}): a 10% price increase lowers sales by about ${e}%.`],
  // promotions
  [/^Avec -(\d+) ?%$/, (_, a) => `With -${a}%`],
  [/^Unités sur (\d+) jours$/, (_, a) => `Units over ${a} days`],
  [/^Stock insuffisant : la promo devrait écouler environ (\d+) unités, il n'en reste que (\d+)\. Vous risquez la rupture en pleine promo\.$/, (_, a, b) => `Not enough stock: the promotion should sell about ${a} units, only ${b} are left. You risk running out mid-promotion.`],
  [/^Le prix promo \((.+)\) est sous le coût \((.+)\) : chaque vente fait perdre de l'argent\.$/, (_, a, b) => `The promo price (${n(a)}) is below cost (${n(b)}): every sale loses money.`],
  [/^Il faut \+(.+) de ventes pour compenser la remise ; on en attend \+(.+)\. Gain de marge estimé : (.+)\.$/, (_, a, b, c) => `Sales must rise +${n(a)} to offset the discount; +${n(b)} is expected. Estimated margin gain: ${n(c)}.`],
  [/^La hausse de ventes attendue \(\+(.+)\) compense tout juste la remise\. Intéressant seulement pour gagner des clients ou écouler du stock\.$/, (_, a) => `The expected sales uplift (+${n(a)}) only just offsets the discount. Worth it only to win customers or clear stock.`],
  [/^Il faudrait \+(.+) de ventes pour compenser la remise, on n'en attend que \+(.+)\. Perte de marge estimée : (.+)\. Essayez une remise plus faible\.$/, (_, a, b, c) => `Sales would need to rise +${n(a)} to offset the discount, only +${n(b)} is expected. Estimated margin loss: ${n(c)}. Try a smaller discount.`],
  [/^⚖ À afficher : prix de référence (.+) \(le plus bas des 30 derniers jours sur ce canal\), soit une remise annoncée de (.+?)\.(?: Attention : le prix a été plus bas récemment, la remise affichable \((.+)\) est inférieure à la remise réelle sur le prix actuel \((.+)\)\.)?$/, (_, a, b, c, d) => `⚖ To display: reference price ${n(a)} (lowest of the last 30 days on this channel), i.e. an advertised discount of ${n(b)}.${c ? ` Warning: the price was lower recently, so the advertisable discount (${n(c)}) is smaller than the actual discount on the current price (${n(d)}).` : ""}`],
  [/^⚖ Le prix promo \((.+)\) n'est pas inférieur au prix le plus bas des 30 derniers jours \((.+)\) : ne l'annoncez pas comme une réduction\.$/, (_, a, b) => `⚖ The promo price (${n(a)}) is not below the lowest price of the last 30 days (${n(b)}): don't advertise it as a discount.`],
  [/^Hausse de ventes prévue : (.+?), d'après (.+)\. Hausse nécessaire pour ne pas perdre de marge : (.+)\.$/, (_, a, s, c) => `Expected sales uplift: ${n(a)}, based on ${source(s)}. Uplift needed to avoid losing margin: ${n(c)}.`],
  [/^\(marge (.+)\)\.$/, (_, a) => `(margin ${n(a)}).`],
  [/^Le plan : (.+) de marge$/, (_, a) => `The plan: ${n(a)} margin`],
  [/^(\d+) promos? à lancer ensemble : \+(.+?) de marge attendue pour (.+?) de remise accordée sur (.+?) de budget\.(.*)$/, (_, k, g, u, b, reste) => `${k} promotion${k > 1 ? "s" : ""} to run together: +${n(g)} expected margin for ${n(u)} of discounts, out of a ${n(b)} budget.${suite(reste)}`],
  [/^(.+) · ventes (.+)$/, (_, c, v) => `${c} · sales ${n(v)}`],
  [/^Total \(budget (.+)\)$/, (_, a) => `Total (budget ${n(a)})`],
  [/^Gain total avant cannibalisation : (.+), dont (.+) perdus parce que des produits proches sont en promo en même temps\.$/, (_, a, b) => `Total gain before cannibalisation: ${n(a)}, of which ${n(b)} is lost because similar products are on promotion at the same time.`],
  [/^(\d+) promo\(s\) rentable\(s\) seule\(s\), mais pas retenue\(s\)$/, (_, a) => `${a} promotion(s) profitable on their own, but not selected`],
  [/^(\d+) produit\(s\) écarté\(s\)$/, (_, a) => `${a} product(s) excluded`],
  [/^(.+) : \+(.+) pour (.+) de remise$/, (_, p, g, c) => `${p}: +${n(g)} for ${n(c)} of discount`],
  [/^stock insuffisant \((\d+) pour environ (\d+) ventes\)$/, (_, a, b) => `not enough stock (${a} for about ${b} sales)`],
  [/^(.+) : (coût d'achat inconnu|stock insuffisant .+|la promo ferait perdre de la marge|le prix a été aussi bas ces 30 derniers jours : .+)$/, (_, p, r) => `${p}: ${t(r)}`],
  [/^Recherche (exacte|recuit simulé) en (.+) s\.$/, (_, m, s) => `${m === "exacte" ? "Exact search" : "Simulated annealing search"} in ${n(s)} s.`],
  // alertes
  [/^(\d+) nouvelle\(s\) alerte\(s\)\.$/, (_, a) => `${a} new alert(s).`],
  [/^(.+) a passé « (.+) » de (.+) à (.+) \((.+)\)\. Vérifiez votre positionnement\.$/, (_, c, p, a, b, v) => `${c} moved “${p}” from ${n(a)} to ${n(b)} (${n(v)}). Check your positioning.`],
  [/^« (.+) » : (.+) est à (.+), soit (.+) de moins que votre prix \((.+)\)\.$/, (_, p, c, a, e, b) => `“${p}”: ${c} is at ${n(a)}, i.e. ${n(e)} below your price (${n(b)}).`],
  [/^« (.+) » est vendu (.+) pour un coût de (.+) : marge sous le minimum de (.+)\.$/, (_, p, a, b, m) => `“${p}” sells at ${n(a)} for a cost of ${n(b)}: margin below the ${n(m)} minimum.`],
  [/^« (.+) » : plus que (\d+) en stock, soit environ (\d+) jours de ventes\. Réapprovisionnez ou évitez toute promo\.$/, (_, p, s, j) => `“${p}”: only ${s} left in stock, about ${j} day${j === "1" ? "" : "s"} of sales. Restock or avoid any promotion.`],
  [/^« (.+) » se vend (.+) fois plus vite que d'habitude cette semaine\.$/, (_, p, v) => `“${p}” is selling ${n(v)} times faster than usual this week.`],
  [/^« (.+) » se vend (.+) de moins que d'habitude cette semaine\.$/, (_, p, v) => `“${p}” is selling ${n(v)} less than usual this week.`],
  // données
  [/^✓ (.+)$/, (_, a) => `✓ ${t(a)}`],
  [/^Format reconnu : (.+?)\. (\d+) ajout\(s\), (\d+) mise\(s\) à jour(?:, (\d+) ligne\(s\) ignorée\(s\))?\.$/, (_, f, a, m, i) => `Format recognised: ${t(f)}. ${a} added, ${m} updated${i ? `, ${i} row(s) skipped` : ""}.`],
  [/^(\d+) ligne\(s\) à vérifier$/, (_, a) => `${a} row(s) to check`],
  [/^Ligne (\d+) : (.+)$/, (_, l, e) => `Row ${l}: ${t(e)}`],
  [/^date illisible « (.*) »$/, (_, a) => `unreadable date “${a}”`],
  [/^canal inconnu « (.*) » : créez-le d'abord dans Canaux$/, (_, a) => `unknown channel “${a}”: create it first in Channels`],
  [/^Nouveau magasin créé : (.+)$/, (_, a) => `New store created: ${a}`],
  [/^Format de fichier non reconnu\. Colonnes attendues : (.+)\.$/, (_, a) => `File format not recognised. Expected columns: ${a.replace(/ ou /g, " or ").replace(/CSV simple/g, "simple CSV")}.`],
  [/^(.+) \((API|pages web), (\d+) produit\(s\)\)$/, (_, nm, ty, k) => `${nm} (${ty === "API" ? "API" : "web pages"}, ${k} product(s))`],
  [/^(\d+) prix trouvé\(s\)(?:, (\d+) problème\(s\))?\.$/, (_, a, b) => `${a} price(s) found${b ? `, ${b} problem(s)` : ""}.`],
  [/^Produit inconnu : (.+)$/, (_, a) => `Unknown product: ${a}`],
  [/^Canal inconnu : (.+)$/, (_, a) => `Unknown channel: ${a}`],
  [/^Valeur invalide pour (.+)\.$/, (_, a) => `Invalid value for ${a}.`],
  // réglages et canaux
  [/^(.+) \(créée le (.+)\)$/, (_, a, d) => `${a} (created ${n(d)})`],
  [/^CA (\d+) jours$/, (_, a) => `Revenue ${a} days`],
  [/^papier, tous les (\d+) j max\.$/, (_, a) => `paper, every ${a} days max.`],
  [/^Désactiver « (.+) » \?$/, (_, a) => `Deactivate “${a}”?`],
  // rapport hebdomadaire
  [/^Rapport hebdomadaire · (.+?)(?: · semaine du (.+))?$/, (_, b, d) => `Weekly report · ${b}${d ? ` · week of ${n(d)}` : ""}`],
  [/^Du (.+) au (.+), comparé aux 7 jours précédents\. Tous canaux\.$/, (_, a, b) => `From ${n(a)} to ${n(b)}, compared with the previous 7 days. All channels.`],
  [/^Traiter (\d+) alerte\(s\) urgente\(s\), en commençant par : (.+)$/, (_, k, a) => `Handle ${k} urgent alert(s), starting with: ${t(a)}`],
  [/^Examiner (\d+) recommandation\(s\) de prix : gain de marge estimé (.+) par semaine si elles sont appliquées\.$/, (_, k, g) => `Review ${k} price recommendation(s): estimated margin gain of ${n(g)} per week if applied.`],
  [/^Surstock sur « (.+) » \((\d+) jours de ventes\) : une remise de (\d+) % pendant 7 jours resterait rentable \((.+)\)$/, (_, p, j, r, e) => `Overstock on “${p}” (${j} days of sales): a ${r}% discount for 7 days would remain profitable (${t(e)})`],
  [/^Surstock sur « (.+) » \((\d+) jours de ventes\) : aucune remise simple n'est rentable, envisagez un lot ou un cadeau\.$/, (_, p, j) => `Overstock on “${p}” (${j} days of sales): no simple discount is profitable, consider a bundle or a gift.`],
  [/^Marge brute (.+) du CA$/, (_, a) => `Gross margin ${n(a)} of revenue`],
  [/^Part du chiffre d'affaires réalisée en promotion : (.+)\. Recommandations de prix en attente : (\d+)\.?$/, (_, a, b) => `Share of revenue made on promotion: ${n(a)}. Price recommendations pending: ${b}.`],
  [/^(\d+) vendus(?: \(contre (\d+)\))?$/, (_, a, b) => `${a} sold${b ? ` (vs ${b})` : ""}`],
  [/^Changements de prix \((\d+) dernières semaines\) et effet sur les ventes$/, (_, a) => `Price changes (last ${a} weeks) and effect on sales`],
  [/^Aucun changement de prix sur les (\d+) dernières semaines\.$/, (_, a) => `No price change in the last ${a} weeks.`],
  [/^(.+) de ventes\/jour$/, (_, a) => `${n(a)} sales/day`],
  [/^(\d+) (moins cher que le marché|dans le marché|plus cher que le marché)$/, (_, k, p) => `${k} ${t(p)}`],
  [/^Sur des semaines que le modèle n'avait pas vues, l'erreur de prévision des ventes hebdomadaires est de (.+), contre (.+) pour une méthode naïve \(moyenne des 4 semaines précédentes\), soit (.+) d'erreur en moins\.$/, (_, a, b, c) => `On weeks the model had not seen, the weekly sales forecast error is ${n(a)}, against ${n(b)} for a naive method (average of the previous 4 weeks), i.e. ${n(c)} less error.`],
  [/^Généré par Curseur · (.+) · données de la boutique, traitées en local\.$/, (_, d) => `Generated by Curseur · ${n(d)} · store data, processed locally.`],
  [/^(\d{4}-\d{2}-\d{2}) : (.+)$/, (_, d, v) => `${d}: ${n(v)}`],
  [/^Étiquettes à changer · (.+)$/, (_, a) => `Labels to change · ${a}`],
  [/^Changements de prix du (.+) au (.+) · (\d+) étiquette\(s\) · cochez chaque étiquette posée\.$/, (_, a, b, k) => `Price changes from ${a} to ${b} · ${k} label(s) · tick each label once it's on the shelf.`],
].filter(([, f]) => f);

function source(s) {
  let m;
  if ((m = s.match(/^vos (\d+) jours de promo passés \((.+) à −(.+)\)$/))) return `your ${m[1]} past promo days (${n(m[2])} at −${n(m[3])})`;
  if ((m = s.match(/^la sensibilité au prix \((.+)\)$/))) return `price sensitivity (${t(m[1])})`;
  return n(s);
}
function suite(reste) {
  return reste
    .replace(/ La cannibalisation entre produits proches coûte environ (.+?)\./, (_, a) => ` Cannibalisation between similar products costs about ${n(a)}.`)
    .replace(" Le plan évite de mettre deux produits de la même catégorie en promo en même temps.", " The plan avoids putting two products from the same category on promotion at the same time.")
    .replace(/ Avec (.+?) de budget, le gain passerait à (.+?) : chaque euro en plus rapporterait (.+?)\.$/, (_, a, b, c) => ` With a ${n(a)} budget, the gain would rise to ${n(b)}: each extra euro would earn ${n(c)}.`);
}

const NOMBRE_SEUL = /^[\s\d.,:+\-−–—€%×()/  ]+$|^\d{1,2} (janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)( \d{4})?$/;
function traduire(core) {
  if (Object.prototype.hasOwnProperty.call(EN, core)) return EN[core];
  for (const [re, f] of REGLES) { const m = core.match(re); if (m) return f(...m); }
  const fin = core.match(/^(.*\S)(\.|:| ·| —)$/);
  if (fin) { const r = traduire(fin[1]); if (r != null) return r + (fin[2] === ":" ? ":" : fin[2]); }
  if (core.includes(" · ")) {
    const parts = core.split(" · "), tr = parts.map(x => traduire(x));
    if (tr.some(x => x != null)) return parts.map((x, i) => tr[i] ?? x).join(" · ");
  }
  if (NOMBRE_SEUL.test(core)) { const r = n(core); if (r !== core) return r; }
  return null;
}
function T(s) {
  if (LANGUE !== "en" || s == null) return s;
  const m = String(s).match(/^(\s*)([\s\S]*?)(\s*)$/);
  const core = m[2].replace(/\s+/g, " ");
  if (!core) return s;
  const r = traduire(core);
  return r == null ? s : m[1] + r + m[3];
}
window.T = T; window.dec = dec; window.LANGUE = LANGUE; window.LOC = LOC;

// ---------- traduction de la page, au fil des changements ----------
const SAUTER = "script,style,textarea,[translate=no]";
const ATTRS = ["placeholder", "aria-label", "title"];
function traduireTexte(nd) {
  const p = nd.parentElement || nd.parentNode;
  if (!p || (p.closest && p.closest(SAUTER))) return;
  if (p.tagName === "OPTION" && !p.hasAttribute("value")) return;
  const v = nd.nodeValue, r = T(v);
  if (r !== v) nd.nodeValue = r;
}
function traduireAttrs(el) {
  if (el.closest("script,style,[translate=no]")) return;
  for (const a of ATTRS) { const v = el.getAttribute(a); if (v) { const r = T(v); if (r !== v) el.setAttribute(a, r); } }
  const de = el.getAttribute("data-en");
  if (de != null && el.textContent !== de) el.textContent = de;
}
function traduireArbre(racine) {
  if (racine.nodeType === 3) { traduireTexte(racine); return; }
  if (racine.nodeType !== 1) return;
  traduireAttrs(racine);
  racine.querySelectorAll("*").forEach(traduireAttrs);
  const tw = document.createTreeWalker(racine, 4);
  let nd; while ((nd = tw.nextNode())) traduireTexte(nd);
}
if (LANGUE === "en") {
  const lancer = () => {
    document.title = T(document.title);
    traduireArbre(document.body);
    new MutationObserver(muts => {
      for (const m of muts) {
        if (m.type === "childList") m.addedNodes.forEach(traduireArbre);
        else if (m.type === "characterData") traduireTexte(m.target);
        else if (m.type === "attributes") traduireAttrs(m.target);
      }
    }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  };
  if (document.body) lancer(); else document.addEventListener("DOMContentLoaded", lancer);
}

// ---------- sélecteur de langue ----------
document.addEventListener("DOMContentLoaded", () => {
  const s = document.getElementById("choix-langue");
  if (!s) return;
  s.value = LANGUE;
  s.addEventListener("change", () => {
    try { localStorage.setItem("curseur-langue", s.value); } catch (e) { /* rien */ }
    const u = new URL(location.href); u.searchParams.delete("lang");
    location.replace(u.href);
  });
});
