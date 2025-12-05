# Déployer le bot sur Railway

## Étapes pour mettre le bot en ligne sur Railway

### 1. Préparer GitHub
- Initialisez un repository Git :
  ```bash
  git init
  git add .
  git commit -m "Initial commit"
  ```
- Créez un repository sur GitHub et poussez votre code
  ```bash
  git remote add origin https://github.com/votre-pseudo/bot-discord.git
  git push -u origin main
  ```

### 2. Créer un compte Railway
- Allez sur https://railway.app
- Connectez-vous avec GitHub
- Créez un nouveau projet

### 3. Lier le repository
- Cliquez sur "Deploy from GitHub"
- Sélectionnez votre repository
- Railway détectera automatiquement le Procfile et requirements.txt

### 4. Configurer les variables d'environnement
- Dans le dashboard Railway, allez dans "Variables"
- Ajoutez la variable d'environnement :
  ```
  DISCORD_TOKEN = votre_token_discord_ici
  ```

### 5. Activer le worker
- Allez dans "Deployments"
- Assurez-vous que le "worker" est en cours d'exécution (pas seulement le web dyno)

### 6. Vérifier les logs
- Cliquez sur "Logs" pour voir les messages du bot
- Cherchez le message "Démarrage du bot..."

## ⚠️ IMPORTANT : Problème connu
Les fichiers JSON (tickets.json, roleselectors.json, etc.) sont réinitialisés à chaque redémarrage du bot sur Railway car le système de fichiers n'est pas persistant.

**Solution :** Utilisez une base de données comme MongoDB Atlas (gratuit) pour stocker les données.

## Aide supplémentaire
- Documentation Railway : https://docs.railway.app
- Support Discord bot : https://discordpy.readthedocs.io

- [build]
builder = "NIXPACKS"

[build.nixpacksConfig]
pythonVersion = "3.12"
```

**If using `runtime.txt`:**
```
python-3.12
```

### Option 2: Install audioop-lts (Compatibility Package)
Add this to your `requirements.txt`:
```
audioop-lts
```

This package provides the `audioop` module for Python 3.13+.

### Option 3: Update discord.py
Make sure you're using the latest version of discord.py, which has better Python 3.13 support:
```
discord.py>=2.4.0
```

## Quick Fix for Railway:

1. **Create or update `runtime.txt`** in your project root:
```
   python-3.12
```

2. **Redeploy** your application

This will ensure Railway uses Python 3.12 instead of 3.13, avoiding the `audioop` issue entirely.

If you're not using voice features in your Discord bot, you could also try installing discord.py without voice support:
```
pip install discord.py[speed]

