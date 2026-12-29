# Yesgate

[English](README.md) · **Français**

**Laissez un assistant IA travailler sur votre projet, et gardez le dernier mot.**

Yesgate tourne sur votre propre ordinateur, entre votre assistant et votre projet. L'assistant lit les dossiers que
vous avez listés, et demande les commandes que vous avez listées. Aucune commande ne part avant votre oui, donné avec
votre passkey (clé d'accès), et chaque décision est inscrite dans un journal signé.

Il fonctionne avec l'assistant que vous utilisez déjà, et avec l'abonnement que vous avez déjà. Yesgate n'appelle
jamais lui-même un modèle d'IA : il ne demande aucune clé d'API, et il n'ajoute aucun coût au token.

<img src="docs/images/approval.png" width="640" alt="La page d'approbation, qui est en anglais. La demande deploy-site montre sa commande exacte, le dossier où elle s'exécute, sa durée maximale, l'heure de la demande et la raison donnée par l'assistant. Deux boutons : approuver avec une passkey, et refuser.">

> **Première version (0.1).** Elle tourne sur un seul ordinateur, pour une seule personne. Personne d'extérieur au
> projet n'a relu sa sécurité. Lisez [ce qu'elle ne protège pas](docs/threat-model.md#what-is-not-protected) avant de
> compter sur elle. Le point principal : un assistant qui a aussi un terminal sur le même ordinateur peut la
> contourner.

Cette page traduit la [page d'accueil en anglais](README.md). L'outil, sa page d'approbation et les guides détaillés
sont en anglais.

**Sur cette page :** [À quoi ça sert](#à-quoi-ça-sert) · [Ce que votre projet y gagne](#ce-que-votre-projet-y-gagne) ·
[Comment se passe une action](#comment-se-passe-une-action) · [Ce qu'il vous faut](#ce-quil-vous-faut) ·
[Installer](#installer) · [Brancher votre assistant](#brancher-votre-assistant) ·
[Choisir ce qui est permis](#choisir-ce-qui-est-permis) ·
[Garder votre projet en sécurité](#garder-votre-projet-en-sécurité) · [Pour qui c'est fait](#pour-qui-cest-fait) ·
[Les commandes de tous les jours](#les-commandes-de-tous-les-jours) · [Tous les guides](#tous-les-guides)

## À quoi ça sert

Un assistant qui ne fait que répondre à des questions ne peut pas toucher à votre projet. Il devient plus utile, et
plus dangereux, dès qu'il peut agir : lire vos fichiers, publier votre site, envoyer votre code.

**MCP**, le [Model Context Protocol](https://modelcontextprotocol.io/docs/getting-started/intro), est le standard
ouvert qui permet à un assistant d'utiliser de tels outils. Un programme qui les propose est un *serveur MCP*. Yesgate
en est un.

<img src="docs/images/fr/what-is-mcp.svg" width="640" alt="Un assistant IA se branche, par une même prise appelée MCP, sur plusieurs serveurs : un agenda, une base clients, et Yesgate, qui donne accès à votre propre projet.">

Yesgate donne à votre assistant un moyen d'agir, et une limite qu'il ne peut pas déplacer :

<img src="docs/images/fr/without-and-with.svg" width="640" alt="Avec un accès direct, l'assistant peut faire tout ce que peut faire votre compte, sur les fichiers, les secrets et la production, et vous l'apprenez après coup. En passant par Yesgate, il lit les dossiers listés, vous dites oui aux commandes listées, et tout le reste est refusé. Vous décidez avec une passkey, et chaque décision est notée.">

Votre assistant demande peut-être déjà avant de lancer quelque chose. Gardez ce réglage, et voyez
[ce que Yesgate y ajoute](docs/questions.md#my-assistant-already-asks-before-it-acts-why-add-this).

## Ce que votre projet y gagne

- **Vous pouvez confier davantage.** L'assistant prépare le travail et demande. Il ne vous reste qu'à décider.
- **Une erreur s'arrête à la question.** Un assistant qui se trompe, ou qu'un texte lu a induit en erreur, peut
  demander, et rien de plus. Il envoie le nom d'une action et une raison. Il ne peut pas changer un mot de la
  commande.
- **Vos clés restent hors de sa portée.** La clé qui publie votre site peut être donnée à la seule commande approuvée.
- **Vous pouvez montrer ce qui s'est passé.** Ce qui a été demandé, quelle passkey a dit oui, quand, et comment cela a
  fini, dans un journal où une ligne modifiée se remarque.
- **Vous pouvez tout arrêter.** Un bouton bloque la lecture et l'exécution, et met fin à une commande en cours. Lever
  l'arrêt demande une passkey.
- **Vous ne dépendez de personne.** Le code est ouvert, sans compte ni télémétrie, et il fonctionne avec plusieurs
  assistants.
- **Vous gardez l'abonnement que vous avez.** Yesgate n'appelle jamais un modèle d'IA : il ne demande aucune clé
  d'API, et il n'ajoute aucune facturation au token. Votre assistant fait le travail dans son propre abonnement, par
  exemple Claude Code connecté avec un abonnement Claude. Voyez
  [ce que cela coûte](docs/requirements.md#what-it-costs).

Quelques exemples. [Ce que vous pouvez en faire](docs/use-cases.md) donne les fichiers complets de chacun.

| Vous voulez | L'assistant peut | Vous approuvez |
|---|---|---|
| [Poser des questions sur un projet](docs/use-cases.md#ask-questions-about-a-project) | lire un dossier et y chercher | rien : aucune commande n'est listée |
| [Sauvegarder avant un changement](docs/use-cases.md#back-up-before-a-change) | demander une sauvegarde | chaque sauvegarde |
| [Publier un site web](docs/use-cases.md#publish-a-web-site) | demander la publication | chaque publication |
| [Envoyer du code sur GitHub](docs/use-cases.md#send-code-to-github) | demander l'envoi | chaque envoi |

## Comment se passe une action

<img src="docs/images/fr/one-action.svg" width="640" alt="Un : vous demandez, dans votre assistant, de publier les nouveaux prix. Deux : Yesgate montre la commande exacte. Trois : vous décidez sur votre propre écran. Avec un oui et votre passkey, quatre : la commande s'exécute une seule fois, et cinq : la demande, l'approbation et le résultat sont inscrits dans un journal signé. Avec un non, rien ne s'exécute, l'assistant est prévenu, et le refus est inscrit lui aussi.">

Un oui vaut pour une seule demande. Il sert une seule fois, et il est perdu s'il n'est pas utilisé dans les 5 minutes.
Une demande restée sans réponse expire au bout d'une heure. La page garde les dernières sous vos yeux :

<img src="docs/images/history.png" width="640" alt="La liste des demandes récentes, en anglais, chacune avec son heure, sa raison et son résultat : une refusée, deux terminées et approuvées avec la passkey nommée Laptop.">

## Ce qu'il vous faut

| Il vous faut | Détails |
|---|---|
| Un ordinateur | Windows, macOS ou Linux, avec environ 250 Mo de disque et 100 Mo de mémoire |
| [Docker](https://docs.docker.com/get-started/get-docker/) | Une version récente, avec Compose |
| Un navigateur récent et une passkey | Touch ID, Windows Hello, un téléphone ou une clé de sécurité |
| Un assistant qui tourne sur votre ordinateur | Par exemple Claude Code, Claude Desktop ou VS Code |
| Un projet que vous savez restaurer | Dans Git, avec une sauvegarde |

Yesgate est gratuit, et il ne demande aucune clé d'API. [Ce qu'il vous faut](docs/requirements.md) donne les versions
exactes, le coût de chaque élément, et ce qui a été essayé jusqu'ici.

## Installer

```sh
git clone https://github.com/DevLane-IT/yesgate.git
cd yesgate
cp config.example.toml config.toml
docker compose build
```

Créez le jeton (token) que votre assistant utilisera. C'est un mot de passe entre l'assistant et Yesgate, fabriqué sur
votre ordinateur. Ce n'est pas une clé d'API, et il ne coûte rien :

```sh
echo "YESGATE_TOKEN=$(docker compose run --rm --no-deps server yesgate new-token)" > .env
```

Dans Windows PowerShell, écrivez-le plutôt ainsi, car `>` enregistrerait le fichier dans un encodage que Docker ne
sait pas lire :

```powershell
"YESGATE_TOKEN=$(docker compose run --rm --no-deps server yesgate new-token)" | Out-File -Encoding ascii .env
```

Démarrez, puis lisez le code d'installation (setup code) :

```sh
docker compose up -d --wait
docker compose logs authority
```

Ouvrez <http://localhost:8765>, saisissez le code, et créez votre passkey. Utilisez `localhost` : la page ne répond
pas sur `127.0.0.1`. Ajoutez une deuxième passkey dès que possible, au cas où vous perdriez la première.

<img src="docs/images/setup.png" width="640" alt="La première page, en anglais : enregistrez votre première passkey. Deux champs, le code d'installation et le nom de cette passkey, et le bouton qui crée la passkey.">

## Brancher votre assistant

**En HTTP**, par exemple avec [Claude Code](https://code.claude.com/docs/en/mcp). Le jeton est dans `.env` :

```sh
claude mcp add --transport http yesgate http://localhost:8766/mcp --header "Authorization: Bearer YOUR_TOKEN"
```

Un autre assistant a besoin des deux mêmes choses : l'adresse `http://localhost:8766/mcp`, et l'en-tête
`Authorization` avec la valeur `Bearer YOUR_TOKEN`.

**Avec une commande**, pour les assistants qui lancent eux-mêmes leurs serveurs, comme
[Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers). Aucun jeton n'est nécessaire.
Dans une configuration JSON :

```json
{
  "mcpServers": {
    "yesgate": {
      "command": "docker",
      "args": ["compose", "-f", "/full/path/to/yesgate/compose.yaml", "exec", "-T", "server", "yesgate", "stdio"]
    }
  }
}
```

Les assistants qui ne tournent que sur le web, comme claude.ai dans un navigateur, ne peuvent pas atteindre votre
ordinateur. Cette version ne les prend pas en charge.

Demandez ensuite à votre assistant : *« Utilise yesgate pour afficher la taille du workspace. »* La demande apparaît
sur la page d'approbation.

## Choisir ce qui est permis

1. Donnez vos dossiers au serveur dans un nouveau fichier, `compose.override.yaml`. Gardez `:ro` (lecture seule), sauf
   si une action doit y écrire :

   ```yaml
   services:
     server:
       volumes:
         - /home/me/projects/site:/workspace:ro
   ```

2. Listez les dossiers et les actions dans `config.toml`. [L'exemple](config.example.toml) explique chaque réglage, et
   [ces quatre cas](docs/use-cases.md) sont prêts à copier.
3. Appliquez : `docker compose up -d --wait --force-recreate`

Si une action a besoin d'un programme absent de l'image, ajoutez son paquet Debian dans `.env`, par exemple
`EXTRA_PACKAGES="git openssh-client"`. Sous Linux, si votre utilisateur n'a pas le numéro 1000, ajoutez aussi
`YESGATE_UID` et `YESGATE_GID` avec les résultats de `id -u` et de `id -g`. Après l'un ou l'autre de ces changements,
relancez `docker compose build`, puis appliquez.

| Outil que voit l'assistant | Demande votre approbation |
|---|---|
| `list_folders`, `list_dir`, `read_file`, `search`, `list_actions` | non |
| `request_action` | la demande |
| `run_action` | l'attend, s'exécute une seule fois, renvoie le résultat |

## Garder votre projet en sécurité

Yesgate demande avant une action. Il ne sait pas en annuler une, et il ne contrôle que ce qui passe par lui. Donc :

- **Gardez un moyen de revenir en arrière.** Mettez le projet dans Git, et une sauvegarde ailleurs.
- **Gardez les secrets hors** des dossiers que lit l'assistant.
- **Commencez petit** : un seul dossier, en lecture seule, et aucune action. Ajoutez ensuite les actions une par une.
- **Fermez les autres portes.** Un agent de code a un terminal : faites-le tourner dans un autre compte ou dans une
  machine virtuelle, sans vos clés.
- **Utilisez une clé par action**, limitée à ce que fait cette action.
- **Lisez la commande**, pas seulement la raison, avant de dire oui.
- **Contrôlez le journal** de temps en temps, et notez ailleurs le nombre de lignes et la dernière empreinte (Last
  hash) qu'il affiche.

[Gérer et sécuriser votre projet](docs/secure-your-project.md) explique chaque point, avec les commandes, ce qu'il
faut faire une fois par mois, et quoi faire quand quelque chose se passe mal.

## Pour qui c'est fait

**Oui, si** une seule personne s'occupe du projet, si votre assistant tourne sur votre ordinateur, et si vous voulez
lui confier quelques actions précises.

**Pas encore, si :**

- plusieurs personnes doivent approuver, ou s'en servir ensemble ;
- votre assistant ne tourne que sur le web ;
- votre assistant a un terminal dans votre propre compte, et vous voulez l'y laisser : Yesgate est alors une habitude,
  pas une barrière ;
- il vous faut un produit livré avec une assistance, ou qui a passé une revue de sécurité extérieure.

## Les commandes de tous les jours

Lancez-les dans le dossier de Yesgate.

| Pour | Commande |
|---|---|
| voir s'il tourne | `docker compose ps` |
| appliquer un changement de `config.toml` | `docker compose up -d --wait --force-recreate` |
| contrôler le journal | `docker compose exec authority yesgate-authority verify-log` |
| lire le journal | `docker compose exec authority cat /var/lib/yesgate/audit.log` |
| mettre à jour | `git pull`, puis `docker compose build`, puis `docker compose up -d --wait` |
| l'éteindre, en gardant les passkeys et le journal | `docker compose down` |
| tout supprimer pour de bon | `docker compose down --volumes` |

`verify-log` trouve une ligne modifiée, retirée ou ajoutée au milieu. Il ne peut pas savoir que des lignes manquent à
la *fin* : gardez ailleurs le nombre de lignes et la dernière empreinte qu'il affiche, et comparez plus tard.

### Si vous perdez toutes vos passkeys

```sh
docker compose stop authority
docker compose run --rm authority yesgate-authority reset-passkeys
docker compose up -d --wait
docker compose logs authority
```

La remise à zéro est inscrite dans le journal, et un nouveau code d'installation s'affiche. Si le bouton d'arrêt était
enclenché, il le reste.

## Tous les guides

Les guides sont en anglais.

| Guide | À lire pour |
|---|---|
| [Ce que vous pouvez en faire](docs/use-cases.md) | copier un exemple complet |
| [Ce qu'il vous faut](docs/requirements.md) | vérifier votre ordinateur, le coût, et ce qui a été essayé |
| [Gérer et sécuriser votre projet](docs/secure-your-project.md) | préparer le projet, et en prendre soin |
| [Questions et vocabulaire](docs/questions.md) | comprendre MCP, les passkeys, et ce que Yesgate ajoute |
| [Modèle de menace](docs/threat-model.md) | savoir ce qui est protégé, ce qui ne l'est pas, et comment marchent les deux services |

## Contribuer et sécurité

Voyez [CONTRIBUTING.md](CONTRIBUTING.md) pour proposer un changement, et [SECURITY.md](SECURITY.md) pour signaler un
problème de sécurité en privé. C'est un petit projet : les tickets (issues) sont lus, sans délai promis, et la
sécurité passe d'abord.

Sous licence [Apache License 2.0](LICENSE).
