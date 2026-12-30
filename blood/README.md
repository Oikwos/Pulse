# Pulse en Blood (essai)

Portage de `../src` en [Blood](https://github.com/anomalyco/blood) 0.0.28 (pré-alpha). La version Rust reste la référence.
**Pas pour la production** : la pile TLS utilisée est `tls.Unaudited`.

```sh
blood pkg lock && blood test && blood build -o pulse && ./pulse
```

Mêmes variables que la version Rust : `PULSE_DB`, `PULSE_ADDR`.

## Mesures (30/12/2026, Windows 11, Ryzen 5 5500)

| | Rust | Blood |
|---|---|---|
| Binaire release (octets) | 8 908 288 | 7 624 192 |
| Lignes hors vides et commentaires (sans tests) | 1 047 | 1 679 |
| Mémoire, 100 moniteurs TCP à 5 s (octets) | 12 587 008 | 38 912 000 |
| Fils d'exécution | 10 | 136 |

## Parité vérifiée

- Fuzzing différentiel de l'API : 8 graines de 1 500 requêtes, 11 023 comparées (statut, en-têtes, corps), 0 écart.
  977 chemins refusés par le serveur HTTP de Blood ne sont pas comparés (voir plus bas).
- WebSocket : poignée de main, `ping`, fermeture, battements identiques.
- Comportement : 61 observations (vérifications, redirections, planification, charge, valeurs extrêmes), 7 écarts, tous ci-dessous.

Les harnais de comparaison ne sont pas dans le dépôt.

## Écarts restants

Imposés par Blood ou ses bibliothèques :

- Chemins avec octets non ASCII, `%2F`, `%20` ou `%ff` : refusés ou routés autrement.
- Requêtes des vérifications HTTP : `User-Agent: blood` et `Connection: close` en plus ; `Content-Type` ajouté quand il y a un corps.
- Méthodes HTTP hors standard (`PURGE`, `post` en minuscules) envoyées en `GET`.
- La base ne peut pas être ouverte par un autre programme pendant que le serveur tourne.
- 128 vérifications en parallèle au plus (Rust : sans limite).

Textes d'erreur système : ceux de Linux sont écrits en dur ; sous Windows, Rust affiche ceux de Windows.
Erreurs TLS : texte différent (lu dans le code, non comparé).

Non testé : Linux, HTTPS, milliers de moniteurs, Slack et Telegram réels, base déjà remplie par la version Rust.
