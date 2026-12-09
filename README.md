![logo](public/logo.png)

---

> A supercharged git repository manager.

# Fonctionnalités

| Domaine | Commandes |
| --- | --- |
| Dépôts | `list`, `status`, `info`, `stats`, `clone`, `remote ls`, `find`, `tag`, `icon`, `rename`, `rm`, `export`, `bootstrap` |
| Git | `pull`, `update`, `fetch`, `exec`, `unpushed`, `commit`, `legacy` |
| Espace de travail | `ui`, `cd`, `edit`, `origin`, `run`, `doctor` |
| Dépôts virtuels | `ls`, `cat`, `tree`, `open`, `shell`, `materialize`, `mount` |
| Réglages | `init`, `profile`, `config`, `help` |

- **Sélecteurs** partout : `omg pull tag:work !state:dirty`, `omg exec @dirty -- git stash`, `@all`, `@missing`, `@virtual`, `@attention`.
- **`--json`** sur les commandes de lecture, pour les scripts (`omg --json status | jq`).
- **Intégration shell** : `eval "$(omg init zsh)"` donne un vrai `omg cd` (sélecteur flou avec fzf si présent,
  `omg cd api/src`) et la complétion des commandes, dépôts, tags, profils et chemins `repo:path`.
- **Profils d'identité** : `omg profile add work --email me@acme.com --ssh-key ~/.ssh/id_acme --match 'github.com/acme/**'
  --forge github.com=me-acme@env:ACME_TOKEN`. omg écrit un fichier git par profil et l'inclut dans chaque dépôt :
  un `git commit` tapé à la main utilise la bonne identité, la bonne clé SSH et le bon jeton (helper de credentials,
  jeton lu dans une variable ou une commande, jamais stocké). `omg doctor` repère les emails qui fuient.
- **Forges** (GitHub, GitLab) : raccourcis `gh:owner/repo`, `gl:group/repo`, `omg remote ls gh:acme` marque ce qui est
  déjà cloné, `omg info` affiche étoiles, PR, issues et dernière release (et propose `omg update`).
- **Dépôts virtuels** : `omg clone gh:torvalds/linux --virtual` ne télécharge que l'arbre (clone partiel git). On parcourt
  avec `omg ls linux:drivers`, `omg cat linux:README`, `omg shell linux` (ls, cd, cat, find, grep...), chaque fichier lu
  est récupéré à la demande. `omg materialize linux --sparse drivers/gpu` le transforme en vrai dépôt.
  `omg mount ~/fs` expose les dépôts comme un système de fichiers en lecture seule (FUSE).
- **Extensible** : commandes en plugins (entry points `omg.commands` ou `~/.omg/plugins/*.py`), hooks
  (`~/.omg/hooks/post_clone`...), voir [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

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
