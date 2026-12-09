![logo](public/logo.png)

---

> A supercharged git repository manager.

# Fonctionnalités

- cloner un repo
- lister les repos sur la machine
- trier les repos
- taguer les repos
  - comportement spécifique
- informations sur les repos (GitStatus Surcharged)
  - summary
  - release
  - last commit
  - readme
  - location
- mettre à jour un repos (tirer une releaser si dispo)
- cd repos
- commit repos

# Interface

Le TUI d'omg s'inspire de LazyVim avec le thème [Catppuccin](https://catppuccin.com) :
palette truecolor (repli automatique en 256 couleurs), icônes Nerd Font, bordures arrondies,
badges façon lualine.

| `omg` | `omg list` |
| --- | --- |
| ![dashboard](public/screenshots/help.png) | ![list](public/screenshots/list.png) |
| `omg info api` | `omg pull` / thème latte |
| ![info](public/screenshots/info.png) | ![pull](public/screenshots/pull.png) ![latte](public/screenshots/latte.png) |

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

Python 3.10 ou plus récent, aucune dépendance.

```bash
pip install .            # installe la commande `omg`
pip install -e ".[dev]"  # mode développement, avec pytest
python -m pytest
```

## Commandes personnalisées

Un fichier `~/.omg/plugins/<nom>.py` qui définit `entrypoint(argv)` devient la commande `omg <nom>`.
Une constante `DESCRIPTION` l'affiche dans le tableau de bord. Les commandes internes restent prioritaires.

## Données

- **Registre** : `~/.omg/repositories.json`, au format versionné (`schema_version`). Il est écrit de façon
  atomique et sous verrou. Un fichier corrompu est mis de côté (`.corrupted-<date>`), jamais écrasé.
- **Dépôts disparus du disque** : ils restent enregistrés (un disque externe débranché ne vide plus le registre).
  On les oublie avec `omg rm --missing`.
- **`omg run`** affiche chaque script nouveau ou modifié de `.omg/scripts.json` et demande une approbation
  avant de l'exécuter.

![Alt](https://repobeats.axiom.co/api/embed/e3eb5636dcedcb8bb775a54880ad2855b4f47e37.svg "Repobeats analytics image")
