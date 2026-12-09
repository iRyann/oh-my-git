![logo](public/logo.png)

---

> **git gère un dépôt. omg gère tous les vôtres.**

`git` est excellent… à l'intérieur d'**un** dépôt. Mais un développeur en a des dizaines : le monorepo du
travail, les microservices, les dotfiles, les projets perso, les libs qu'on lit sans y contribuer. Pour tout
ce qui se passe *entre* les dépôts, git n'a pas de réponse, et on finit avec des `for d in */; do (cd $d && git pull); done`,
des alias shell, un mauvais email dans l'historique et du code oublié sur une machine.

omg est la couche au-dessus : il connaît tous vos dépôts, sait qui vous êtes dans chacun et vous laisse agir
sur un, dix ou cent dépôts avec la même commande. Il ne remplace pas git : dans un dépôt, vous continuez à taper
`git commit`, et omg a simplement fait en sorte qu'il utilise la bonne identité.

## Ce que git ne fait pas

| Situation | Avec git seul | Avec omg |
| --- | --- | --- |
| « Où est ce dépôt déjà ? » | `cd ~/dev/…/…`, `find ~ -name .git` | `omg cd api` (recherche floue, complétion) |
| Lundi matin : tout mettre à jour | une boucle shell, séquentielle, qui s'arrête au premier conflit | `omg pull` : en parallèle, fast-forward seulement, résumé par dépôt |
| « Qu'est-ce qui demande mon attention ? » | `git status` dans chaque dossier | `omg status` : seulement les dépôts sales, en retard, divergents ou en conflit |
| Changer de machine / partir en congé | espérer avoir tout poussé | `omg unpushed` : commits non poussés, branches sans upstream, stashes, fichiers non commités, partout |
| Perso et pro sur le même poste | `git config user.email` à la main dans chaque clone, clés SSH via `~/.ssh/config` bricolé, mauvais email découvert après coup | `omg profile` : identité, clé SSH, signature et jeton appliqués automatiquement selon le remote ; `omg doctor` repère les fuites |
| Lancer une commande partout | `for` + `cd` + gestion d'erreurs | `omg exec tag:backend -- npm audit` |
| Lire le code d'un gros dépôt sans le cloner | cloner des Go, ou naviguer sur le site web | `omg clone gh:torvalds/linux --virtual` puis `omg ls`, `omg cat`, `omg shell` : seuls les fichiers lus sont téléchargés |
| Nouveau poste | se souvenir de tout ce qu'on avait cloné, et où | `omg export` sur l'ancien, `omg bootstrap omg.json` sur le nouveau |
| « Quels repos de l'orga n'ai-je pas ? » | page web de l'orga, comparaison à l'œil | `omg remote ls gh:acme --missing` |
| Lancer le projet | lire le README pour trouver `npm run dev` / `make` / `just` | `omg run` : détecte package.json, Makefile, justfile |

Tout se filtre avec des **sélecteurs** : `omg pull tag:work`, `omg exec @dirty -- git stash`,
`omg status !tag:archive`, `profile:perso`, `state:behind`… et chaque commande de lecture sort du `--json` pour vos scripts.

## Démarrer en 2 minutes

```bash
pip install -e .                 # depuis le clone (Python 3.10+, aucune dépendance) ; vérifier : omg --version
eval "$(omg init zsh)"           # dans ~/.zshrc : vrai `omg cd` + complétion (bash, fish aussi)
omg find ~/dev                   # enregistre tous les dépôts trouvés
omg profile add work --email me@acme.com --ssh-key ~/.ssh/id_acme --match 'github.com/acme/**'
omg status                       # ce qui demande votre attention
```

> `zsh: bad pattern` ou `'init' is not an omg command` au moment du `eval` : le `omg` du PATH est une
> ancienne installation. Réinstallez depuis le clone (`pip install -e .`) et vérifiez avec `which omg` et `omg --version`.

## Toutes les commandes

| Domaine | Commandes |
| --- | --- |
| Dépôts | `list`, `status`, `info`, `stats`, `clone`, `remote ls`, `find`, `tag`, `icon`, `rename`, `rm`, `export`, `bootstrap` |
| Git sur plusieurs dépôts | `pull`, `fetch`, `exec`, `unpushed`, `update`, `commit`, `legacy` |
| Espace de travail | `ui`, `cd`, `edit`, `origin`, `run`, `doctor` |
| Dépôts virtuels | `ls`, `cat`, `tree`, `open`, `shell`, `materialize`, `mount` |
| Réglages | `init`, `profile`, `config`, `help` |

`omg help <commande>` détaille chacune, avec des exemples.

### Profils d'identité, en détail

`omg profile add work --email me@acme.com --ssh-key ~/.ssh/id_acme --match 'github.com/acme/**' --forge github.com=me-acme@env:ACME_TOKEN`

omg écrit un fichier de config git par profil et l'inclut (`include.path`) dans chaque dépôt concerné. Résultat :
un `git commit` ou `git push` tapé à la main utilise la bonne identité, la bonne clé SSH et le bon jeton HTTPS
(via un helper de credentials ; le jeton est lu dans une variable ou une commande comme `gh auth token`,
jamais stocké). Les nouveaux clones reçoivent le profil dont les règles correspondent au remote.

### Dépôts virtuels, en détail

`omg clone --virtual` fait un clone partiel git (`--filter=blob:none --depth=1`) : l'arborescence complète
tient en quelques Ko, et chaque fichier n'est récupéré qu'au moment où on le lit (`omg cat`, `omg open`,
`omg shell`). `omg materialize linux --sparse drivers/gpu` le transforme en vrai dépôt limité aux dossiers
voulus. `omg mount ~/fs` expose tous les dépôts comme un système de fichiers en lecture seule (FUSE).

### Extensible

Commandes en plugins (entry points `omg.commands` ou `~/.omg/plugins/*.py`), hooks (`~/.omg/hooks/post_clone`…).
Voir [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

# Interface

Le TUI d'omg s'inspire de LazyVim avec le thème [Catppuccin](https://catppuccin.com) :
palette truecolor (repli automatique en 256 couleurs), icônes Nerd Font, bordures arrondies,
badges façon lualine.

| `omg` | `omg list` |
| --- | --- |
| ![dashboard](public/screenshots/help.png) | ![list](public/screenshots/list.png) |
| `omg info api` | `omg pull` / thème latte |
| ![info](public/screenshots/info.png) | ![pull](public/screenshots/pull.png) ![latte](public/screenshots/latte.png) |
| `omg ui` | `omg stats` |
| ![ui](public/screenshots/ui.png) | ![stats](public/screenshots/stats.png) |
| `omg profile` / `omg tree api` | `omg doctor` |
| ![profile](public/screenshots/profile.png) ![tree](public/screenshots/tree.png) | ![doctor](public/screenshots/doctor.png) |

- `omg list` : branche, changements (`+` indexés, `~` modifiés, `-` supprimés, `?` non suivis, stash),
  avance/retard sur l'upstream (`⇡` / `⇣`), dernier commit et tags. Options `-l` (cartes détaillées),
  `-g` (grille compacte), `-d` (seulement les dépôts à traiter), `-s name|recent|status`, `-S` (sans appel git).
- `omg info [alias]` : tableau de bord d'un dépôt (résumé du README, release, langages, contributeurs, derniers commits).
- `omg pull` : résumé par dépôt (mis à jour, à jour, ignoré, en échec), fast-forward only par défaut (`-r` pour rebase).

## Configuration

```bash
omg config                    # affiche la configuration
omg config theme macchiato    # mocha (défaut), macchiato, frappe, latte
omg config nerd-font false    # glyphes unicode simples si pas de Nerd Font
```

Variables d'environnement : `OMG_THEME`, `OMG_NERD_FONT=0`, `NO_COLOR`, `OMG_COLOR=always|never`,
`OMG_HOME` (dossier de données, `~/.omg` par défaut), `OMG_DEBUG=1`.

Options globales : `omg --version`, `omg --debug <commande>` (affiche la trace complète d'une erreur),
`omg --no-color <commande>`.

## Installation et développement

Python 3.10 ou plus récent, aucune dépendance pour le cœur.

```bash
pip install .            # installe la commande `omg`
pip install ".[ui]"      # + omg ui (Textual)
pip install ".[fuse]"    # + omg mount (FUSE : libfuse sous Linux, macFUSE sous macOS)
pip install -e ".[dev]"  # mode développement, avec pytest
eval "$(omg init bash)"  # dans ~/.bashrc (zsh : ~/.zshrc, fish : omg init fish | source)
python -m pytest
```

## Commandes personnalisées

Un fichier `~/.omg/plugins/<nom>.py` qui expose `COMMAND = MaCommande()` (une sous-classe de
`omg.core.command.Command`) devient la commande `omg <nom>`, avec aide, complétion et `--json`.
L'ancien format (`entrypoint(argv)` et `DESCRIPTION`) reste accepté. Un paquet pip peut aussi déclarer
des commandes via le groupe d'entry points `omg.commands`. Les commandes internes restent prioritaires.

## Données

- **Registre** : `~/.omg/repositories.json`, au format versionné (`schema_version`). Il est écrit de façon
  atomique et sous verrou. Un fichier corrompu est mis de côté (`.corrupted-<date>`), jamais écrasé.
- **Dépôts disparus du disque** : ils restent enregistrés (un disque externe débranché ne vide plus le registre).
  On les oublie avec `omg rm --missing`.
- **`omg run`** affiche chaque script nouveau ou modifié de `.omg/scripts.json` et demande une approbation
  avant de l'exécuter.

![Alt](https://repobeats.axiom.co/api/embed/e3eb5636dcedcb8bb775a54880ad2855b4f47e37.svg "Repobeats analytics image")
