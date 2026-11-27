# SONDE by QITO · démo

**SONDE** est un tableau de bord de contrôle pour le logiciel de gestion **Mercator** : sessions ouvertes, documents verrouillés, ventes du jour, annulations de caisse, prix anormaux, journal d'audit, santé du serveur SQL et alertes.

Ce dépôt est la **version de démonstration** : l'application tourne sur une **fausse base Mercator** générée à chaque démarrage (`sonde_demo.py`). Aucune connexion SQL Server n'est nécessaire et **toutes les données sont fictives** (personnes, sociétés, montants, postes).

## Lancer la démo

```bash
pip install -r requirements.txt
streamlit run app.py
```

On arrive sur l’écran de connexion, déjà rempli : identifiant **demo**, mot de passe **demo**, avec le choix du thème (Workspace par défaut, ou Ardoise). Après l’animation de démarrage, le tableau de bord est vide : bouton DISPOSITION pour y épingler les modules.

## Mettre la démo en ligne (Streamlit Community Cloud)

1. Sur [share.streamlit.io](https://share.streamlit.io), **Create app** → dépôt `gillesconrardy/sonde`, branche `main`, fichier `app.py`.
2. Dans *Advanced settings*, choisir Python 3.12. Aucun secret n'est nécessaire.
3. **Deploy**.

## Comment fonctionne le mode démo

- Le fichier `MODE_DEMO` (ou la variable d'environnement `SONDE_DEMO=1`) active le mode démo.
- `app.py` est le même code que la version installée chez les clients : sa fonction `query()` envoie chaque requête à `sonde_demo.py`, qui répond avec des tables pandas construites pour la journée (utilisateurs, sessions, verrous, pièces, caisse, audit, vues système…).
- La licence et la connexion SQL Server sont désactivées ; le compte demo / demo fonctionne toujours. Les réglages (disposition des modules, alertes) sont enregistrés dans une base SQLite locale (`sonde.db`), remise à zéro à chaque redéploiement.

© QITO
