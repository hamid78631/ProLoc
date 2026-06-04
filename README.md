# ProLoc Outillage — Setup Odoo 17 (Docker)

Guide de mise en route Odoo 17 avec Docker Desktop sur Windows.

## Prérequis

- Windows 10/11
- Docker Desktop installé et **lancé** (icône baleine dans la barre de tâches)
- Cohérence : Docker Desktop doit utiliser WSL2 (réglage par défaut depuis 2022)

## 1. Préparation du dossier de travail

Ouvre **PowerShell** (clic droit sur Démarrer → *Terminal* ou *Windows PowerShell*) et exécute :

```powershell
# Crée le dossier principal et descends dedans
mkdir C:\Users\DELL\ProLoc -Force
cd C:\Users\DELL\ProLoc

# Crée les sous-dossiers
mkdir config -Force
mkdir addons -Force
```

Tu dois maintenant avoir l'arborescence :

```
C:\Users\DELL\ProLoc\
├── config\
└── addons\
```

## 2. Copier les fichiers fournis

Place ces 2 fichiers (qui t'ont été livrés) :

- `docker-compose.yml` → dans `C:\Users\DELL\ProLoc\`
- `odoo.conf` → dans `C:\Users\DELL\ProLoc\config\`

Vérification :

```powershell
ls -Recurse
```

Tu dois voir `docker-compose.yml` à la racine et `config\odoo.conf`.

## 3. Démarrage d'Odoo

Toujours depuis `C:\Users\DELL\ProLoc\` dans PowerShell :

```powershell
docker compose up -d
```

La première fois, Docker télécharge les images `odoo:17` et `postgres:15` (environ 1-2 GB total). Compte 3-10 minutes selon ta connexion.

Une fois terminé, tu verras :

```
[+] Running 3/3
 ✔ Network proloc_default     Created
 ✔ Container proloc_db        Started
 ✔ Container proloc_odoo      Started
```

Vérifie que les conteneurs tournent :

```powershell
docker compose ps
```

Tu dois voir `proloc_db` et `proloc_odoo` en état `running`.

Suivre les logs Odoo (Ctrl+C pour quitter le suivi sans arrêter Odoo) :

```powershell
docker compose logs -f odoo
```

Attends de voir une ligne du genre :
```
odoo.service.server: HTTP service (werkzeug) running on ... port 8069
```

## 4. Première connexion et création de la base

Ouvre ton navigateur sur : **http://localhost:8069**

Tu tombes sur la page **Database Manager**. Remplis le formulaire :

| Champ | Valeur |
|---|---|
| **Master Password** | `admin` (déjà configuré dans odoo.conf) |
| **Database Name** | `proloc` |
| **Email** | `admin@proloc.ma` (ou ce que tu veux) |
| **Password** | choisis-en un fort, **NOTE-LE** |
| **Phone number** | (optionnel) |
| **Language** | Français (FR) |
| **Country** | Morocco |
| **Demo data** | **Décoche** (on veut une base propre) |

Clique sur **"Create database"**. Compte 1-2 minutes.

Tu arrives ensuite dans **Odoo connecté en admin**. Bravo, ton SI tourne.

## 5. Commandes utiles

```powershell
# Arrêter Odoo (les données persistent)
docker compose stop

# Redémarrer Odoo
docker compose start

# Restart complet (utile si tu changes odoo.conf)
docker compose restart

# Voir les logs en temps réel
docker compose logs -f odoo

# Voir les logs PostgreSQL
docker compose logs -f db

# Tout arrêter et supprimer les conteneurs (les volumes données SONT préservés)
docker compose down

# Tout arrêter ET supprimer les bases de données (reset complet)
docker compose down -v
```

## 6. En cas de souci

**Le port 8069 est déjà utilisé**
```powershell
netstat -ano | findstr :8069
```
Identifie le PID et termine le process, ou change le port dans `docker-compose.yml` (ex. `"8070:8069"` → accès via http://localhost:8070).

**Erreur "cannot connect to the Docker daemon"**
Docker Desktop n'est pas lancé. Lance-le et attends que l'icône soit verte.

**Lancement très lent / page blanche au démarrage**
Normal le premier coup, Odoo initialise les tables. Patiente 30s à 2 min.

**Permission refusée sur les volumes**
Docker Desktop → Settings → Resources → File Sharing → vérifier que `C:\Users\DELL` est partagé.

## 7. Prochaine étape

Une fois Odoo lancé et la base `proloc` créée, on passe à :
- **Phase 2C** : Installation des modules standards Odoo (Contacts, Inventaire, Achats, Facturation, Maintenance)
- **Phase 2D** : Configuration de ces modules pour le contexte ProLoc

À toi de jouer.
