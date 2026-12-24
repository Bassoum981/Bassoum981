# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Nature du dépôt

Dépôt de **README de profil GitHub** (`Bassoum981/Bassoum981`). Le README n'est que du HTML qui assemble des cartes SVG ; tout le contenu visuel est **généré** par `scripts/generate.py` et commité dans `assets/` par une GitHub Action quotidienne.

GitHub n'affiche le README de profil que s'il est à la racine (`README.md`) et n'exécute que les workflows de `/.github/workflows/` : ne pas déplacer ces fichiers dans un sous-dossier. Les chemins `assets/…` du README, `scripts/**` du workflow et `OUT_DIR` du script sont relatifs à la racine.

## Commandes

Prérequis : Python 3.10+ et Pillow. Pas de tests ni de linter configurés. En local (macOS), la commande `python` n'existe pas et le `python3` de Homebrew refuse `pip install` global (PEP 668) : utiliser un venv `.venv/` (ignoré par git). La CI, elle, utilise `python` via `actions/setup-python`.

```bash
python3 -m venv .venv && .venv/bin/pip install "pillow==11.*"   # une seule fois
.venv/bin/python scripts/generate.py --mock                       # aperçu hors ligne, données factices (seed fixe)
GITHUB_TOKEN=xxx .venv/bin/python scripts/generate.py             # données réelles via l'API GraphQL GitHub
```

`--mock` écrase les SVG commités dans `assets/` avec des données factices : après l'aperçu, lancer `git restore assets/` et ne pas commiter ces fichiers (la CI les régénère au push de `scripts/**`).

Les SVG sont écrits dans `assets/` ; ouvrir `README.md` ou les SVG dans un navigateur pour vérifier le rendu.

Variables d'environnement : `GH_STATS_TOKEN` (prioritaire, PAT fine-grained en lecture seule du compte principal, pour inclure son privé), sinon `GITHUB_TOKEN` ; `GH_STATS_TOKEN_2` (même chose, créé depuis le compte secondaire) ; `PROFILE_USERNAME` (défaut `Bassoum981`) ; `SECONDARY_USERNAME` (défaut `Ibrahim-bassoum`, chaîne vide = un seul compte). En local, `GH_STATS_TOKEN=$(gh auth token)` donne l'équivalent du compte principal.

## Architecture de `scripts/generate.py`

Script unique, sans dépendance hors stdlib + Pillow (HTTP via `urllib`).

- **Configuration en tête de fichier** : identité (`FIRST_NAME`, `TAGLINE`…), `ABOUT_LOG` (entrées affichées façon `git log --graph`), `STACK` (colonnes de la carte stack, entrées `(nom, icône, couleur de marque)`), palette (base sombre `BG`/`TXT`/`DIM`/`FAINT`/`GRAYS` + accent vert GitHub `ACCENT`, heatmap verte `HEAT`), `LANG_COLORS` (couleurs Linguist pour la grille des langages, inconnu → `OTHER_LANG`), largeur commune `W = 1000`. Modifier le contenu du profil = modifier ces constantes, puis mettre à jour à la main les `alt` et `href` correspondants de `README.md` (`STACK`, `ABOUT_LOG`, `TAGLINE`, `PORTFOLIO_URL`, `SECONDARY_USERNAME`…). Si `SECONDARY_USERNAME` est vidé, retirer aussi le bouton du README et `assets/btn-github.svg`, que le script ne supprime pas.
- **Logos** : `scripts/icons/*.svg` sont des icônes Simple Icons (CC0, viewBox 24×24, un seul `<path>`) commitées dans le dépôt pour que le script reste hors ligne ; `load_icon()` en extrait le tracé. Ajouter une techno = télécharger `https://cdn.jsdelivr.net/npm/simple-icons@latest/icons/<slug>.svg` dans ce dossier. Icône absente (Riverpod) → `None` = pastille monogramme ; Java utilise `openjdk` recoloré. `readable()` éclaircit automatiquement les couleurs de marque trop sombres pour le fond (contraste ≥ 3:1).
- **Données (deux comptes fusionnés)** : `fetch_account()` fait une requête GraphQL (`QUERY`) par compte → `Account` (valeurs brutes, tailles de langages en octets, calendrier par date) ; `merge_accounts()` additionne tout (compteurs, followers, tailles de langages, contributions jour par jour) en un `Stats`, consommé par les cartes. La fusion est volontairement invisible sur les cartes (choix de l'utilisateur). Un token ne voit le privé que de son propriétaire : sans `GH_STATS_TOKEN_2`, le compte secondaire est interrogé avec le token principal (public seul). Les requêtes portent sur les repos non-forks publics et privés visibles par le token ; `EXCLUDED_LANGS` retire le code généré par les templates Flutter (C++, CMake, Swift…). `QUERY` lit au plus 100 repos par compte et 10 langages par repo, sans pagination : au-delà, étoiles, langages et repos privés sont sous-comptés (`repos` reste exact via `totalCount`). `mock_stats()` fournit un `Stats` sans réseau.
- **Primitives SVG** : `svg_doc()` encapsule chaque carte (fond, bordure, CSS d'animation `fade`/`rise`/`blink` avec respect de `prefers-reduced-motion`) ; `pixel_text()` dessine du texte avec la police bitmap 5×7 `FONT` — elle ne contient que les lettres de « IBRAHIM BASSOUM » : tout autre caractère devient un espace, ajouter le glyphe si le nom change.
- **Portrait du header** : `scripts/avatar.png` (photo détourée, fond transparent) est prioritaire sur l'avatar GitHub via `local_avatar()`, en mode réel comme en `--mock`. Réglages : `AVATAR_CROP` (cadrage tête + épaules en px source), `AVATAR_BRIGHTNESS`, `AVATAR_COLORS`. Une photo avec transparence est rendue en couleur et suit la silhouette ; sans transparence (avatar GitHub), on revient au rendu niveaux de gris + vignette circulaire. Le niveau de gris a été écarté pour la photo : il rendait mal le teint sur fond sombre.
- **Cartes** : `render_header` (portrait pixelisé via Pillow + nom en pixel font), `render_about`, `render_stack`, `render_stats` (barres en échelle racine + grille 10×10 des langages), `render_streak` (heatmap type GitHub, semaine commençant le dimanche, niveaux par quartiles ; `streaks()` ne casse pas la série si aujourd'hui est à 0).
- **Badges GitHub** : `fetch_achievements()` lit le HTML public de `github.com/<login>?tab=achievements` pour les deux comptes (badges absents de `QUERY`), fusionne en gardant le meilleur palier, et `render_achievements()` intègre les illustrations d'origine en base64 (un SVG affiché via `<img>` ne charge pas d'image externe). Pas de pixelisation des badges (choix de l'utilisateur). Si la page est inaccessible ou illisible, avertissement sur stderr et `assets/achievements.svg` existant conservé : une carte figée = vérifier `parse_achievements()`.
- **Bas du README** : `render_contact()` (carte d'appel vers `PORTFOLIO_URL`) et `render_button()` (boutons email et compte secondaire). Une image dans un README GitHub n'est cliquable que dans son ensemble, et les liens à l'intérieur du SVG sont ignorés : chaque lien est donc une image séparée, enveloppée dans un `<a>` du README. L'adresse email n'est volontairement pas dans le script, seulement dans le `mailto:` du README.
- `main()` écrit `header/about/stack/stats/achievements/streak/contact.svg` et `btn-email.svg`, plus `btn-github.svg` si `SECONDARY_USERNAME` est défini, tous référencés par `README.md`.

Les SVG sont du texte construit à la main par f-strings : échapper tout contenu dynamique avec `escape()`, et garder les attributs `role="img"`/`<title>` (accessibilité ; les `alt` du README sont écrits à la main).

## Workflow CI (`.github/workflows/profile.yml`)

Cron quotidien (03:17 UTC), déclenchement manuel, et push sur `main` touchant `scripts/**` ou le workflow. Il génère les SVG puis commite `assets/*.svg` avec `[skip ci]` uniquement s'il y a un diff. Conséquence : les SVG de `assets/` sont des artefacts générés — modifier le script plutôt que les SVG. Le bot commite sur `main` : faire `git pull --rebase` avant de pousser.
