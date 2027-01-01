# Clavier Gigabyte RGB 1.4.2

Petite interface PyQt6 pour le rétroéclairage **mono-zone** du clavier, au-dessus du pilote `gigabyte-kbd`.


## Fonctionnalités

- Interface sombre style « gaming » : fenêtre sans bordure système, aperçu animé du clavier AZERTY rétroéclairé, couleur d'accent qui suit la couleur du clavier.
![alt text](images/image.png)

- Icône dans la zone de notification : clic gauche pour la fenêtre, clic droit pour le menu.
![alt text](images/image2.png)
- ON/OFF, roue de couleur, 7 préréglages et jusqu'à 3 favoris (10 au total, pastille « + »), code Hex, sélecteur avancé (bouton `···`).
- Luminosité de 0 à 255, affichée en %.
- Mode Caméléon (arc-en-ciel), vitesse réglable, sans écriture sur disque pendant le cycle.
- Bouton « couleur de démarrage » (`gigabyte-kbd startup`).

## Prérequis

- Gigabyte Gaming A16 3TH, clavier USB `0414:8105` ou `0414:8104` (HID LampArray). Le PID peut changer après une mise à jour BIOS/firmware sous Windows ; tout périphérique `0414:*` exposant LampArray est détecté.
- Pilote `/usr/local/bin/gigabyte-kbd` fonctionnel sans `sudo` (dépôt `Gigabyte-Gaming-A16-Linux-KB-Drivers`). **Il n'est pas fourni ici.**
- Lecture et écriture sur le `/dev/hidraw*` du clavier (règles udev du pilote).
- Python 3 et PyQt6.

Vérification :

```bash
gigabyte-kbd info
gigabyte-kbd color 00aaff --intensity 200
```

## Installation selon la distribution

1. Installer le pilote en suivant son propre dépôt.
2. Installer les dépendances :

| Distribution | Commande |
|---|---|
| Debian 13 (cible) | `sudo apt install python3 python3-pyqt6` |
| Ubuntu récent et dérivés | `sudo apt install python3 python3-pyqt6` |
| Fedora | `sudo dnf install python3 python3-pyqt6` |
| Arch, Garuda | `sudo pacman -S python python-pyqt6` |
| openSUSE | `zypper search -i PyQt6` pour vérifier, puis installer le paquet PyQt6 correspondant à votre Python |

3. Depuis le dossier du projet :

```bash
bash install.sh                  # ouvre le menu
~/.local/bin/gigabyte-kbd-gui    # lancement (--tray : fenêtre masquée)
```

Menu : **1** installer, **2** installer avec démarrage automatique, **3** désactiver le démarrage automatique (affiché seulement s'il est activé), **0** quitter. Le choix 1 ne désactive pas un démarrage automatique déjà activé.

Les messages d'erreur de `install.sh` citent `apt` : sur une autre distribution, utiliser le tableau ci-dessus.

## Compatibilité

| Élément | Statut |
|---|---|
| Debian 13 + KDE Plasma 6 Wayland | Cible, à valider |
| Autres distributions avec Plasma | Devrait fonctionner, non testé |
| XFCE, Cinnamon, X11 | Devrait fonctionner, non testé |
| GNOME | Icône seulement avec une extension AppIndicator ; sinon la fenêtre s'affiche et la fermer quitte |
| Distributions immuables (Bazzite, Silverblue) | Non testé |
| Autres claviers Gigabyte | Non testé : détection par vendeur `0414` + LampArray (`VENDOR_ID` / `KNOWN_PIDS` dans `lamparray.py`) |

## Chemins et contenu

### Fichiers du projet

| Fichier | Contenu |
|---|---|
| `gigabyte_kbd_gui.py` | Fenêtre, icône, menu, réglages, appels au pilote |
| `lamparray.py` | Détection du clavier et trames HID du Caméléon |
| `install.sh` / `uninstall.sh` | Installation / désinstallation |
| `icon.svg` | Icône de l'application |
| `README.md` | Ce document |

### Fichiers installés

| Chemin | Contenu |
|---|---|
| `~/.local/share/gigabyte-kbd-gui/` | Les deux fichiers Python (et `__pycache__/` après lancement) |
| `~/.local/bin/gigabyte-kbd-gui` | Lien symbolique vers `gigabyte_kbd_gui.py` |
| `~/.local/share/applications/gigabyte-kbd-gui.desktop` | Entrée du menu d'applications |
| `~/.local/share/icons/hicolor/scalable/apps/gigabyte-kbd-gui.svg` | Icône du menu d'applications |
| `~/.config/autostart/gigabyte-kbd-gui.desktop` | Lancement avec `--tray` (choix 2 du menu) |
| `~/.config/gigabyte-kbd-gui/config.json` | Réglages de l'interface |
| `$XDG_RUNTIME_DIR/gigabyte-kbd-gui.lock` | Verrou empêchant une double instance |

Exemple de `config.json` :

```json
{
  "color": "#00aaff",
  "intensity": 200,
  "speed": 30,
  "on": true,
  "chameleon": false,
  "custom": ["#00aaff"]
}
```

| Clé | Rôle | Valeurs | Défaut |
|---|---|---|---|
| `color` | Dernière couleur fixe choisie | `#rrggbb` | `#00aaff` |
| `intensity` | Luminosité, aussi utilisée par le Caméléon | `0` à `255` (affichée en %) | `200` |
| `speed` | Vitesse de transition du Caméléon | `1` (environ 100 s par cycle) à `100` (environ 1 s) | `30` |
| `on` | Rétroéclairage allumé ou éteint | `true` / `false` | `true` |
| `chameleon` | Mode Caméléon à reprendre au lancement et au rallumage | `true` / `false` | `false` |
| `custom` | Favoris ajoutés avec la pastille « + » (clic droit pour supprimer). Le menu Favoris montre 6 couleurs : celles-ci puis les prédéfinies | jusqu'à 3 `#rrggbb` | vide |

Pour modifier ce fichier à la main, quitter d'abord l'application, sinon elle l'écrase en se fermant. Une clé absente ou du mauvais type reprend sa valeur par défaut. Un fichier illisible ou une `color` invalide fait reprendre toutes les valeurs par défaut.

### Fichiers du pilote (ni installés ni supprimés ici)

| Chemin | Contenu |
|---|---|
| `/usr/local/bin/gigabyte-kbd` | Script du pilote |
| `/etc/gigabyte-kbd.conf` | Couleur de démarrage |
| `~/.config/gigabyte-kbd.conf` | Dernier état, réécrit par `gigabyte-kbd color` |

## Limites

- Une seule zone : pas de couleur par touche.
- L'état affiché vient de `config.json`, pas du matériel. Un changement fait en ligne de commande n'apparaît pas.
- La couleur enregistrée (ou le Caméléon) est renvoyée au lancement de l'application. Après un redémarrage, elle ne revient donc automatiquement qu'avec le démarrage automatique, et seulement une fois la session ouverte.
- Après « couleur de démarrage », l'icône et le champ Hex gardent la dernière couleur choisie.
- Le Caméléon reprend au lancement suivant s'il était actif et le clavier allumé. Une erreur HID (par exemple au retour de veille) l'arrête.
- Chaque réglage est enregistré dès qu'il change (environ 100 ms après le dernier mouvement pour les curseurs).

## Dépannage

| Problème | Action |
|---|---|
| « clavier non détecté » | `lsusb -d 0414:` (PID `8105` ou `8104`) |
| Le CLI ne trouve pas le clavier après une mise à jour Windows | Mettre `product_id=` (vide) ou le nouveau PID dans `~/.config/gigabyte-kbd.conf` et `/etc/gigabyte-kbd.conf` |
| « pas de droits » | `ls -l /dev/hidraw*`, vérifier les règles udev du pilote |
| Couleur bloquée après un plantage | `gigabyte-kbd restore` |
| Voir les logs | Quitter l'application, puis la lancer depuis un terminal |

## Désinstallation

```bash
bash uninstall.sh
```

Supprime l'application, ses lanceurs, le démarrage automatique, les réglages et le verrou. Restent le pilote et ses fichiers, les journaux du système et le dossier du projet (à effacer à la main).
