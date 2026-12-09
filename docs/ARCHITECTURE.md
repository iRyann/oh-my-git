# omg : audit et proposition d'architecture

> Statut : implémenté. Les phases 0 à 6 sont livrées sur la branche `claude/great-galileo-r6xge4`
> (voir §7 pour les écarts entre ce document et le code).

## 1. Audit

### 1.1 Structure et chargement des modules

| # | Constat | Impact |
|---|---------|--------|
| A1 | Les commandes vivent dans `modules/core-modules/` (un tiret, donc pas un package Python). Elles sont chargées par `sys.path.append` puis `importlib.import_module("list")`. | Les noms de commande deviennent des noms de module **globaux** : un plugin `json.py`, `glob.py` ou une lib tierce nommée `config` masque ou est masqué. C'est fragile et ça empêche le packaging propre (wheel). |
| A2 | `config.py` et `repositories.py` ont des effets de bord **à l'import** : création de `~/.omg`, lecture du JSON, `clean_repositories()`. | Le code est intestable (pas d'override de `HOME`/`OMG_HOME`) et une simple autocomplétion paie la lecture du registre. Un registre corrompu est réécrit en silence. |
| A3 | Le registre JSON est écrit directement (`open(..., "w")`), sans écriture atomique, sans verrou, sans numéro de version. | Deux `omg` en parallèle, ou un Ctrl-C pendant l'écriture, peuvent corrompre ou vider `repositories.json`. Aucune migration n'est possible. |
| A4 | Les modules manipulent l'état interne directement : `rename` modifie `REPOSITORIES[...]`, `icon` modifie le dict retourné. | Il n'y a pas de couche service, donc pas d'invariants : `tags` vaut tantôt `None`, tantôt une liste. |
| A5 | La métadonnée d'une commande est dupliquée à trois endroits : `help.COMMANDS`, `autocomplete.REPOSITORY_MODULES` et l'argparse du module. | Chaque nouvelle commande oblige à éditer trois fichiers, et l'autocomplétion se désynchronise. |
| A6 | Les erreurs sont gérées de façon hétérogène : certains modules lèvent une exception, d'autres font `LOG_ERROR` puis `sys.exit`. `make_safe` avale toutes les exceptions sans traceback. `__OMG_Exception` est importé par `run.py`. | Le débogage est difficile (il n'y a pas de `--debug`), et `exceptions` importe le TUI, ce qui crée une dépendance circulaire. |
| A7 | `pyproject.toml` n'a ni `build-system` ni `requires-python` (le code utilise `match`, donc Python ≥ 3.10). Il n'y a ni tests, ni CI, ni `--version`. | Le projet n'est pas installable proprement et toute régression passe inaperçue. |

### 1.2 Sécurité et robustesse

| # | Constat | Correction proposée |
|---|---------|---------------------|
| S1 | `origin` fait `os.system(f"{browser} '{origin}'")`, alors que l'URL vient du `.git/config` d'un dépôt cloné. | Utiliser `subprocess.run([browser, origin])` ou `webbrowser.open`. |
| S2 | `clone` construit `f"clone {url} {path}"` et l'exécute dans un shell. `commit` protège les arguments en ajoutant des `"` à la main, ce qui casse dès que le message contient un guillemet. | Passer partout des listes d'arguments, sans shell. Seul `legacy` (git brut) peut garder une chaîne, via `shlex.split`. |
| S3 | `run` exécute les commandes de `.omg/scripts.json`, qui viennent d'un dépôt cloné et donc potentiellement de n'importe qui. | Faire comme `direnv allow` : à la première exécution (ou quand le fichier change), afficher la commande et demander confirmation, puis mémoriser le hash. |
| S4 | `clone` calcule le chemin par défaut avec `url.split("/")[-1].replace(".git", "")`, ce qui transforme `my.github.io` en `myhub.io`. | Utiliser `removesuffix(".git")`. |
| S5 | `get_repository_from_proxy` renvoie le **premier** dépôt dont le chemin est un préfixe. | Avec des dépôts imbriqués (monorepo et sous-module), on obtient le mauvais dépôt. Il faut prendre le préfixe le plus long. |
| S6 | `icon` accepte seulement `len(icon) == 1`. | Les emojis composés (`❤️`, drapeaux, ZWJ) sont refusés. Il faut compter les graphèmes, pas les code points. |
| S7 | `cd` lance un sous-shell. | Chaque `omg cd` empile un shell (et `exit` ramène au précédent). Il faut une intégration shell, comme zoxide. |

### 1.3 Fonctionnalités

| Commande | Ce qu'elle fait | Ce qui manque |
|----------|-----------------|---------------|
| `list` / `info` | Statut git complet (refonte du TUI) | `--json`, pas de cache, pas de `fetch` préalable : le `⇣` n'est fiable qu'après un fetch. |
| `pull` | Séquentiel, ff-only | Parallélisme (`fetch` en parallèle, puis merge), sélection par profil ou par état (`--behind`). |
| `legacy` | Commande git dans **un** dépôt | La généralisation naturelle est `omg exec <sélecteur> -- <cmd>` sur N dépôts, en parallèle. |
| `find` | Enregistre tout ce qu'il trouve | Pas de mode `--dry-run` ni de sélection interactive. Il enregistre aussi les sous-modules. |
| `clone` | URL complète obligatoire | Pas de raccourci `gh:owner/repo` ni de convention de rangement (`~/src/<host>/<owner>/<repo>`, comme ghq), pas de profil. |
| `autocomplete` | Bash uniquement | zsh et fish manquent ; il faudrait générer les complétions depuis le registre des commandes. |
| Sélection | Chaque commande réimplémente ses filtres (`-t`, `-p`, `-a`…) avec des sémantiques différentes (sous-chaîne ici, préfixe de chemin là). | Il faut un **sélecteur unique**, partagé par toutes les commandes. |

## 2. Architecture cible

### 2.1 Principes

1. **Couches nettes** : `commands` (CLI fine) → `services` (cas d'usage) → `infra` (git, stockage, forges). L'UI ne fait que rendre des objets résultat.
2. **Aucun effet de bord à l'import.** Tout passe par un `Context` construit dans `main()`.
3. **Le dépôt reste un dépôt git normal.** omg écrit de la config git locale plutôt que de devenir un passage obligé : un `git push` lancé à la main doit marcher pareil.
4. **Le cœur n'a aucune dépendance.** Les fonctionnalités lourdes sont des extras optionnels (`omg[ui]`, `omg[fuse]`, `omg[keyring]`).
5. **Tout est extensible par plugin** : commandes, forges, backends de dépôts virtuels et hooks.

### 2.2 Arborescence

```
src/omg/
  __main__.py
  app.py                 # main(): options globales (--json, --profile, --debug, --no-color), dispatch
  context.py             # Context(config, store, profiles, git, ui, forges): injecté partout
  plugins.py             # découverte: entry points "omg.commands"/"omg.forges"/"omg.vfs" + ~/.omg/plugins/*.py

  commands/              # 1 fichier = 1 commande, sans logique métier
    base.py              # class Command: name, help, icon, aliases, repo_args, add_arguments(), run(ctx, args) -> Result
    list.py info.py pull.py exec.py clone.py profile.py vls.py ...

  domain/                # dataclasses pures, sans I/O
    repository.py        # Repository(alias, path, remotes, tags, icons, profile, kind=local|virtual)
    profile.py           # Profile(name, identity, ssh, forges, rules)
    status.py            # RepositoryStatus (actuel core/git.py)
    selector.py          # Selector.parse("tag:work state:dirty api web") -> prédicat

  services/              # cas d'usage, testables avec des fakes
    registry.py          # add/rename/forget, invariants, résolution d'alias/chemin (préfixe le plus long)
    status.py            # statut parallèle + cache (clé = mtime de .git/index + HEAD)
    sync.py              # fetch/pull/push en parallèle
    profiles.py          # résolution et application d'identité
    virtual.py           # dépôts virtuels

  infra/
    store/json_store.py  # écriture atomique (tmp + os.replace), verrou (fcntl/msvcrt), schema_version + migrations
    git/client.py        # GitClient.run(args, cwd, env): jamais de shell; parsers porcelain
    forges/              # interface Forge: list_repos(owner), repo_meta, releases, prs
      github.py gitlab.py gitea.py
    vfs/                 # backends de dépôts virtuels (cf. §4)
    shell/               # scripts d'intégration bash/zsh/fish

  ui/                    # actuel core/tui: theme, icons, components
    render.py            # Result -> TUI | JSON | plain (selon --json / tty)
```

### 2.3 Contrat d'une commande

```python
@command(name="pull", icon="pull", help="Pull repositories", repo_args="many")
class Pull(Command):
    def add_arguments(self, p):
        add_selector_arguments(p)          # aliases, -t, -p, --profile, --state: identique partout
        p.add_argument("-r", "--rebase", action="store_true")

    def run(self, ctx, args) -> Result:
        repos = ctx.registry.select(args.selector)
        return ctx.sync.pull(repos, rebase=args.rebase)   # PullReport, rendu en TUI ou en JSON
```

L'aide, le dashboard et les complétions (bash, zsh, fish) sont **générés** à partir de cette déclaration. `repo_args` indique au moteur de complétion quand proposer des alias.

### 2.4 Sélecteur unique

`omg pull tag:work state:behind`, `omg exec profile:perso -- git gc`, `omg list path:~/oss`.

La syntaxe reste compatible avec les options actuelles (`-t`, `-p`…), qui ne sont que du sucre. On peut définir des sélecteurs nommés dans la config, par exemple `@pro = profile:work tag:!archive`.

### 2.5 Registre v2 (livré en phase 0)

```json
{
  "schema_version": 2,
  "repositories": {
    "api": {
      "path": "/home/me/code/api",
      "origin": "git@github.com:me/api.git",
      "author": "Ada",
      "tags": ["backend"], "icons": ["🚀"],
      "profile": null,
      "kind": "local",
      "added_at": 1765300000
    }
  }
}
```

- **Migration automatique** depuis le format v1 (un dict plat) : `tags: null` devient `[]`, les champs manquants reçoivent leur valeur par défaut, et l'original est conservé sous `repositories.v1.json`.
- **Version plus récente** : un registre écrit par un omg plus récent (`schema_version` supérieur) est refusé au lieu d'être écrasé.
- **Champs pas encore migrés** : `origin` et `author` restent tels quels pour l'instant. Le passage à `remotes` (plusieurs remotes) et le calcul de l'auteur à la volée sont reportés à la phase 1, avec la couche service.
- **Préparation des phases suivantes** : `profile` et `kind` sont déjà présents pour les profils (phase 3) et les dépôts virtuels (phase 5).

### 2.6 Hooks

Les hooks sont des événements (`post_clone`, `pre_pull`, `post_pull`, `profile_changed`…) avec des handlers Python (plugins) ou shell (`~/.omg/hooks/post_clone`). Cas d'usage : lancer `npm i` après un clone, notifier, mettre à jour un index.

## 3. Nouvelles fonctionnalités

Par ordre de valeur pour l'effort :

1. **Intégration shell** (`eval "$(omg init zsh)"`) : un vrai `omg cd` sans sous-shell, des complétions zsh/fish, `omg cd` sans argument qui ouvre un sélecteur flou (fzf s'il est présent, sinon un sélecteur intégré), et un segment de prompt optionnel.
2. **`omg exec <sélecteur> -- <cmd>`** : exécution parallèle avec sortie groupée par dépôt et résumé des codes de retour. Remplace `legacy`, qui deviendra un alias.
3. **`omg status` / `omg fetch`** : fetch en parallèle puis tableau des dépôts à traiter. `omg unpushed` liste tout ce qui n'est pas poussé (branches locales sans upstream, stash, commits en avance), ce qui est idéal avant de changer de machine.
4. **`--json` partout** pour scripter (`omg list --json | jq`).
5. **Manifeste et bootstrap** : `omg export > repos.json`, puis `omg bootstrap repos.json` sur une nouvelle machine (clone de tout, avec tags et profils).
6. **Convention de rangement** (`root = ~/src`, chemin `<host>/<owner>/<repo>`) et raccourcis `gh:owner/repo` / `gl:group/repo`.
7. **Forges** : `omg remote ls gh:my-org` liste les dépôts distants pas encore clonés (ils apparaissent grisés dans `list --all`). `info` affiche le nombre de PR et d'issues ouvertes et la dernière release distante ; `omg update` récupère la dernière release (prévu dans le README).
8. **`omg doctor`** : branches fusionnées à nettoyer, dépôts sans remote, chemins disparus, identité incohérente (cf. §5), scripts non approuvés.
9. **Activité** : `omg stats` affiche une heatmap de commits sur tous les dépôts, comme le graphe de contributions GitHub, dans le style Catppuccin.
10. **UI plein écran** (`omg ui`, extra `omg[ui]` avec Textual), dans l'esprit de lazygit : liste à gauche, panneau `info` à droite, actions au clavier.
11. **Scripts détectés** : `run` lit aussi `package.json`, `Makefile`, `justfile` et `pyproject` en plus de `.omg/scripts.json`.

## 4. Dépôts virtuels

Objectif : pouvoir consulter un dépôt (cd, ls, cat, grep ciblé) sans l'avoir cloné, en ne téléchargeant que ce qu'on regarde.

### 4.1 Options

| Option | Principe | Avantages | Inconvénients |
|--------|----------|-----------|---------------|
| **wget / scraping HTML** | Aspirer les pages web | Rien | Fragile, lent, limité en débit, spécifique à chaque forge et sans authentification propre. **À écarter.** |
| **API de forge** | GitHub : `GET /repos/{o}/{r}/git/trees/{sha}?recursive=1` donne toute l'arborescence en **un** appel ; les contenus viennent de `raw.githubusercontent.com` ou de `/git/blobs/{sha}`. | Rapide pour lister, aucune dépendance à git | Un backend par forge, des quotas (60 requêtes/h sans token, 5000 avec), un arbre tronqué au-delà d'environ 100 000 entrées. |
| **Clone partiel git** (recommandé) | `git clone --bare --filter=blob:none --depth=1` dans `~/.omg/cache/<host>/<owner>/<repo>.git`. L'arborescence est locale, les blobs sont récupérés **à la demande** par git lui-même. | Fonctionne avec **toutes** les forges (GitHub, GitLab, Gitea, auto-hébergé, ssh). L'authentification et les identités sont gérées par git, donc par les profils (§5). On peut ensuite le transformer en vrai clone sans tout retélécharger. | Il faut un serveur qui accepte les filtres (c'est le cas de GitHub, GitLab et Gitea). Le premier `grep -r` télécharge tout. |
| **FUSE** | Monter `~/omg/<repo>` comme un vrai système de fichiers, adossé à l'un des backends ci-dessus | `cd`, `ls`, `vim` et `rg` natifs, sans rien apprendre | Dépendance système (macFUSE sur macOS, WinFsp sur Windows), complexité, cas limites (mmap, écriture). |

**Spike validé sur cette machine** : un clone bare `--filter=blob:none --depth=1` d'un dépôt de 51 fichiers (~1,4 Mo) pèse 2 Kio en local. `git ls-tree` fonctionne sans aucun téléchargement de contenu, et `git cat-file -p HEAD:README.md` récupère **un seul** blob (51 blobs manquants avant, 50 après).

### 4.2 Conception

Un backend expose une interface simple, et plusieurs frontends l'utilisent :

```python
class VirtualSource(Protocol):           # infra/vfs/
    def resolve(self, ref: str) -> str: ...            # branche/tag -> sha (vue figée et cohérente)
    def list(self, sha: str, path: str) -> list[Entry]: ...  # name, type, size, blob_sha
    def read(self, sha: str, path: str) -> bytes: ...
    def materialize(self, dest: str) -> None: ...      # -> vrai clone de travail

class PartialCloneSource(VirtualSource): ...   # par défaut, toute forge
class GitHubApiSource(VirtualSource): ...      # accélérateur optionnel (listing en 1 appel)
```

- **Cache** : il est indexé par sha de blob, qui est immuable, donc il n'y a jamais d'invalidation. Une option `omg cache prune` purge par taille ou par ancienneté (LRU).
- **Registre** : le dépôt est enregistré avec `kind: "virtual"`. Il apparaît dans `list` avec une icône dédiée (nuage), son statut se résume à « derniers commits distants », et `omg fetch` met à jour la vue.

Frontends, par phase :

1. **Commandes ponctuelles** : `omg ls api:src/`, `omg cat api:README.md`, `omg tree api`, `omg open api:src/main.py`. La dernière écrit le fichier dans un fichier temporaire en lecture seule et l'ouvre dans `$EDITOR`. La complétion des chemins `repo:path` passe par le backend.
2. **Shell virtuel** (`omg shell api`) : une boucle interactive avec `cd`, `ls`, `cat`, `less`, `tree`, `grep` (avec un avertissement sur la quantité téléchargée), un prompt style Catppuccin et la complétion. C'est portable, sans dépendance, et ça couvre 90 % du besoin « je jette un œil ».
3. **Sparse et à la demande** : `omg materialize api [--sparse src/]` crée un worktree réel en sparse-checkout. Avec l'intégration shell, `omg cd api/src` ajoute `src/` au sparse-checkout puis fait un vrai `cd`. On obtient ainsi un « cd paresseux » avec de vrais outils, sans FUSE.
4. **FUSE** (extra `omg[fuse]`) : `omg mount` expose tous les dépôts virtuels sous `~/omg/`, en lecture seule. C'est la cerise sur le gâteau, une fois le backend stabilisé.

Recommandation : les phases 1 et 2 d'abord avec `PartialCloneSource`, puis la phase 3. Ne lancer FUSE que s'il y a une vraie demande.

## 5. Profils et identités

### 5.1 Le problème

Sur une même machine, un dépôt « perso » et un dépôt « pro » peuvent différer sur :

- l'identité des commits (`user.name`, `user.email`) ;
- la signature (clé GPG ou SSH) ;
- la **clé SSH**, ce qui est le vrai piège : deux comptes GitHub différents partagent le même hôte `github.com`, et SSH présente la première clé qui marche, donc souvent le mauvais compte ;
- le **token de forge** (API, HTTPS, dépôts virtuels) ;
- éventuellement le proxy ou la CA d'entreprise.

### 5.2 Ce que git sait déjà faire, sur quoi s'appuyer

- `includeIf "gitdir:~/work/"` : de la config selon le dossier.
- `includeIf "hasconfig:remote.*.url:git@github.com:acme/**"` (git ≥ 2.36) : de la config selon l'URL du remote.
- `core.sshCommand = ssh -i ~/.ssh/id_work -o IdentitiesOnly=yes` : la clé SSH, par dépôt.
- `credential.https://github.com/acme.username` avec `useHttpPath` : un compte HTTPS par organisation.

### 5.3 Conception

```jsonc
// ~/.omg/profiles.json  (jamais de secret en clair)
{
  "default": "perso",
  "profiles": {
    "perso": {
      "identity": {"name": "Ryan", "email": "ryan@perso.dev", "signingkey": "~/.ssh/id_perso.pub"},
      "ssh_key": "~/.ssh/id_perso",
      "forges": {"github.com": {"user": "iRyann", "token_cmd": "gh auth token --user iRyann"}},
      "root": "~/src/perso",
      "match": {"remotes": ["github.com:iRyann/**", "github.com/iRyann/**"]}
    },
    "work": {
      "identity": {"name": "Ryan B.", "email": "ryan@acme.com"},
      "ssh_key": "~/.ssh/id_acme",
      "forges": {"github.com": {"user": "ryan-acme", "token_cmd": "pass show acme/github"}},
      "root": "~/src/work",
      "match": {"remotes": ["github.com:acme/**"], "paths": ["~/src/work/**"]}
    }
  }
}
```

**Résolution du profil d'un dépôt**, par priorité :

1. le champ `profile` explicite du registre ;
2. les règles `match`, appliquées sur l'URL du remote puis sur le chemin ;
3. le profil `default`.

`--profile X` force le choix pour une commande.

**Application.** omg écrit des fichiers git standards, puis s'efface ; c'est le principe 3 (§2.1) :

- `~/.omg/profiles/<nom>.gitconfig` contient `user.*`, `core.sshCommand`, la signature et les credentials. Il est régénéré quand le profil change.
- Chaque dépôt reçoit `git config --local include.path ~/.omg/profiles/<nom>.gitconfig`. Modifier l'email d'un profil met donc à jour **tous** ses dépôts d'un coup, et un `git commit` ou un `git push` lancé à la main utilise la bonne identité.
- Avant que le dépôt existe (`clone`, dépôt virtuel), omg passe `git -c core.sshCommand=... clone`, puis ajoute l'include.
- Les secrets ne sont jamais dans les fichiers omg : `token_cmd` (gh, pass, 1Password CLI, keyring) est exécuté à la demande, puis injecté via un credential helper fourni par omg (`omg credential`) ou par variable d'environnement.

**Commandes.**

- `omg profile ls | add | edit | use <nom>` : `use` définit le contexte actif. Par défaut, `list` filtre sur ce profil et `clone` range sous son `root`.
- `omg profile apply [sélecteur]` : (ré)applique l'include sur les dépôts concernés, utile après `find`.
- `omg profile doctor` : détecte un dépôt sans profil, un remote qui ne correspond pas aux règles, des **derniers commits signés avec un autre email que celui du profil** (une fuite d'email pro dans un dépôt perso, par exemple) et une clé SSH qui n'authentifie pas le bon compte (`ssh -T git@github.com` avec la clé du profil).

**Le cas cité.** Sur la machine pro, `omg pull profile:perso` utilise automatiquement la clé SSH et le token perso pour ces dépôts, et `omg pull profile:work` ceux du pro. Il n'y a aucun basculement global ni de `ssh-agent` à jongler. Attention cependant : stocker des clés perso sur une machine d'entreprise peut contrevenir à la politique de sécurité de l'employeur. `doctor` peut le signaler, mais c'est une décision humaine.

`list` et `info` affichent le profil comme une pastille colorée (une couleur par profil).

## 6. Feuille de route

| Phase | Contenu | Pré-requis |
|-------|---------|------------|
| 0. Fondations ✅ | `pyproject` complet (`build-system`, `requires-python >= 3.10`), commandes dans un vrai package, `OMG_HOME`, store atomique et versionné avec migration v1→v2, `--debug`, tests pytest (HOME temporaire et dépôts fixtures, snapshots en `NO_COLOR`), CI GitHub Actions (3.10–3.13, Linux et macOS), corrections S1 à S6 | Aucun |
| 1. Noyau extensible | `Command` et registre, `Context`, sélecteur unique, rendu TUI/JSON, complétions générées, plugins via entry points (avec compatibilité pour `modules/*.py`) | 0 |
| 2. Quotidien | Intégration shell (`omg init`, `cd`, sélecteur flou), `exec`, `fetch`, `status`, `unpushed`, pull parallèle | 1 |
| 3. Profils | §5 complet | 1 |
| 4. Forges | Interface `Forge` (GitHub, puis GitLab), `remote ls`, `clone gh:...`, PR, issues et releases dans `info`, `bootstrap` / `export` | 3 (tokens) |
| 5. Dépôts virtuels | §4, phases 1 à 3 | 3 et 4 |
| 6. Bonus | `omg ui` (Textual), `stats`, FUSE | 5 |

Chaque phase est livrable seule. La phase 0 est la seule bloquante, et elle est petite : quelques jours.


## 7. Livraison

| Phase | Livré | Écarts / reste à faire |
| --- | --- | --- |
| 0 | registre v2, stockage atomique, OMG_HOME, CI | `remotes` multiples du registre reportés |
| 1 | `Command`, catalogue (cœur, entry points, `~/.omg/plugins`), `Context`, sélecteurs, `--json`, complétion, hooks | — |
| 2 | `init` (bash/zsh/fish), `cd` avec picker, `status`, `fetch`, `pull` parallèle, `exec`, `unpushed`, `run` (package.json, Makefile, justfile), `doctor` | — |
| 3 | `profile` (ls, add, set, show, rm, default, apply, doctor), helper `omg credential`, profils dans `clone` | signature x509 non testée |
| 4 | `remote ls`, `export`, `bootstrap`, `update`, résumé forge dans `info` | Bitbucket et Codeberg : raccourcis seulement, pas d'API |
| 5 | clone partiel `--virtual`, `ls`, `cat`, `tree`, `open`, `shell`, `materialize --sparse`, backend `--backend api`, complétion `repo:path` | `grep` du shell télécharge les fichiers lus (avertissement au-delà de 50) |
| 6 | `stats` (heatmap), `ui` (Textual, extra `[ui]`), `mount` (FUSE, extra `[fuse]`) | `mount` testé sur la classe d'opérations seulement (pas de libfuse en CI) |
