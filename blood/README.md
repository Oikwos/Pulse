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
| Lignes | 1171 | ~780 |
| Mémoire après l'essai | 17 à 21 Mo | 15 Mo |
| Compilation release à froid | ~1 min (dépendances comprises) | 25 s |
| Recompilation après une ligne changée | non mesurée | 17 s |

46 observations comparées (API REST, WebSocket, alertes) : 42 identiques. Écarts : message d'erreur TCP, IPv6 en plus
dans la réponse DNS, horodatage, mémoire.

## Différences connues

- 4 vérifications en parallèle au plus (Rust : une tâche par moniteur). Les essais répétés d'un moniteur en panne
  occupent l'une de ces places.
- Le planificateur relit la table des moniteurs chaque seconde.
- WebSocket : les messages du client ne sont pas lus ; un client parti est retiré au premier envoi qui échoue.
- Pas de CORS.
- Non testé : Linux, charge (milliers de moniteurs), notifications Slack et Telegram réelles, base déjà remplie par la version Rust.
