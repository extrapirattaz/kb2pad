# kb2pad · clavier → manette

kb2pad fait de votre clavier et de votre souris une manette **Xbox 360** ou **PS4 (DualShock 4)**. Windows, Steam et les jeux voient une vraie manette branchée.

[English version](README.md)

## État

Version **0.3.0**, prototype. Testé sous Windows 11 avec un Keychron Q3 HE et le pilote ViGEmBus 1.22.0 : tests unitaires et essais de bout en bout avec de vraies entrées Windows, la manette virtuelle relue par XInput. Pas encore essayé dans un vrai jeu.

## Fonctions

- **Clavier Hall Effect** (Keychron HE) : la course réelle de chaque touche est lue, de 0 à 1. Enfoncer W à fond et A à moitié donne une diagonale dosée.
- **Clavier mécanique ordinaire** : chaque touche vaut 0 ou 1 (tout ou rien).
- **Souris** : elle pilote la caméra (stick droit par défaut). Clic droit = LT (viser), clic gauche = RT (tirer), clic molette = R3, molette haut/bas = RB/LB.
- **Souris convertie en vrai déplacement** : un mouvement de souris est un angle, un stick une vitesse de rotation. kb2pad calcule l'angle voulu (DPI de la souris, centimètres pour un tour) et tient le stick le temps qu'il faut pour le parcourir à la vitesse du jeu. Un geste plus rapide que le stick le laisse à fond jusqu'au rattrapage (1 s au plus). L'onglet Souris affiche le calcul, par exemple : 1 cm = 12° = 0,07 s de stick à fond. **Le calcul se désactive** (case « Calcul du déplacement réel ») : le stick suit alors la vitesse de la souris, et le surplus d'un geste rapide est perdu, comme un convertisseur classique.
- **Molette** : chaque cran donne un appui de son bouton (50 ms appuyé, 50 ms relâché), donc le jeu compte chaque cran. Cinq crans au plus attendent leur tour.
- **Assignation dans les deux sens** : cliquez une touche puis choisissez sa fonction de manette. Ou choisissez une fonction, puis appuyez sur sa touche ou cliquez-la. Dispositions ISO et ANSI (détection automatique sur Keychron).
- **Vue test** : les touches s'allument selon leur enfoncement, les sticks et gâchettes bougent en direct, même manette inactive.

## Installation et usage

### Exécutable portable

1. Installez le pilote **ViGEmBus**, qui crée la manette virtuelle. Le bouton « Installer le pilote ViGEmBus… » de l'appli télécharge la version officielle 1.22.0 (Nefarius). Il vérifie son empreinte SHA-256, puis lance l'installation. Windows demande alors l'accès administrateur.
2. Lancez `kb2pad.exe` depuis n'importe quel dossier : pas d'installation, pas besoin de Python.
3. Vérifiez le fichier téléchargé avec l'empreinte SHA-256 publiée avec la version :

```powershell
Get-FileHash .\kb2pad.exe -Algorithm SHA256
```

Le profil est enregistré dans `%APPDATA%\kb2pad\profile.json`.

### Depuis les sources

Windows 10 ou 11, Python 3.12 ou plus récent.

```powershell
python -m venv .venv
```

```powershell
$env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = "true"; .venv\Scripts\python -m pip install -r requirements.txt
```

La variable empêche `vgamepad` de lancer son propre installeur de pilote, plus ancien, pendant le `pip install`.

```powershell
.venv\Scripts\pythonw run.pyw
```

## Lancement

1. Dans le jeu, appuyez sur **Inser** : la manette s'active et se **lie à la fenêtre du jeu**. Le bouton **Activer la manette** fait de même : la manette se lie à la première fenêtre ouverte ensuite. La fenêtre liée s'affiche dans la barre d'état.
2. Dans la fenêtre liée, les touches, clics, crans de molette et mouvements de curseur assignés ne vont plus au jeu. **Partout ailleurs, rien n'est bloqué** : il suffit de changer de fenêtre. Alt et Win ne sont jamais bloquées, donc Alt+Tab marche toujours.
3. La touche marche/arrêt se règle dans l'onglet Manette (« Changer… »), avec trois gestes possibles : 1 appui, 2 appuis rapides ou maintenir 0,8 s.
4. Onglet Souris : indiquez les DPI de la souris et les centimètres pour un tour, puis chronométrez un tour complet stick à fond dans le jeu et reportez la durée dans « Stick : secondes pour un tour ».

**Arrêt d'urgence, toujours actif, impossible à désactiver** : maintenez **Échap 1,5 s**. Ctrl+Alt+Suppr coupe aussi la manette : aucun programme ne peut bloquer cette combinaison. Échap reste réservée à cet usage et ne peut pas devenir la touche marche/arrêt.

## Limites connues

- **Souris et jeux qui la lisent en brut** : Windows transmet toujours les mouvements bruts de la souris aux jeux (mesuré le 2026-12-06). Un jeu de tir qui lit la souris directement la voit donc en plus du stick. Désactivez la souris dans les options du jeu, ou mettez « La souris pilote le stick » sur « aucun ». Le clavier n'a pas ce problème : une touche bloquée est invisible pour tous les jeux.
- **DPI** : kb2pad ne change pas les DPI physiques de la souris (seul le logiciel du fabricant le peut). Indiquez-les dans l'onglet Souris, puis réglez la vitesse en centimètres pour un tour.
- **Conversion souris** : elle suppose que le jeu répond au stick de façon linéaire. Chronométrez un tour complet stick à fond dans le jeu et reportez la durée dans « Stick : secondes pour un tour ».
- **Fenêtre liée** : la liaison se fait par programme. Si le jeu est fermé puis relancé, appuyez deux fois sur Inser pour le relier.
- **Lecture analogique** : seules les touches assignées à un stick ou une gâchette sont lues en analogique, à environ 1,2 ms par touche (environ 76 Hz pour 10 touches, mesuré sur un Q3 HE). La boucle de la manette ne l'attend pas : souris, molette et boutons restent vers 220 Hz. Les boutons suivent le point d'activation réglé dans le clavier.
- **Claviers Hall Effect pris en charge** : les Keychron HE dotés du firmware analogique (commande `0xA9`). Les autres claviers fonctionnent en tout ou rien.
- **ViGEmBus** n'est plus maintenu depuis 2023, mais reste le pilote de référence (DS4Windows, Steam).
- L'exécutable n'est pas signé : Windows SmartScreen peut avertir au premier lancement.

## Tests

```powershell
.venv\Scripts\python -m pip install pytest; .venv\Scripts\python -m pytest -q tests
```

Essais de bout en bout avec de vraies entrées (ils déplacent le curseur et envoient des touches à leurs propres fenêtres d'essai : ne touchez pas au PC pendant ce temps) :

```powershell
.venv\Scripts\python tests\e2e\e2e_block.py
```

```powershell
.venv\Scripts\python tests\e2e\e2e_mouse_wheel.py dist\kb2pad.exe
```

## Compiler l'exécutable

```powershell
.venv\Scripts\python -m pip install pyinstaller==6.22.3
```

```powershell
.venv\Scripts\pyinstaller --noconfirm --clean --onefile --windowed --name kb2pad --collect-binaries vgamepad --distpath dist --workpath build --specpath build run.pyw
```

## Structure

| Fichier | Rôle |
|---|---|
| `kb2pad/hidraw.py` | Accès HID brut Windows (ctypes, sans dépendance) |
| `kb2pad/keychron.py` | Lecture de la course des touches Keychron HE (lecture seule) |
| `kb2pad/hook.py` | Capture globale clavier et souris, blocage, mouvements bruts et molette |
| `kb2pad/mapping.py` | Calcul de l'état de la manette, souris vers stick, appuis de molette, profil |
| `kb2pad/engine.py` | Boucles : entrées, lecture analogique, envoi à la manette virtuelle |
| `kb2pad/vpad.py` | Manette Xbox 360 / DS4 via ViGEmBus |
| `kb2pad/driver.py` | Détection et installation vérifiée du pilote |
| `kb2pad/app.py` | Interface (tkinter) |

## Licence et crédits

Copyright (c) 2026 extrapirattaz. Tous droits réservés (voir [LICENSE](LICENSE)).

- Protocole Keychron : commandes documentées par les projets [lodestone](https://github.com/qt715/lodestone) et [keystick](https://github.com/comus3/keystick), à partir du firmware QMK de Keychron. kb2pad n'envoie que des commandes de lecture au clavier.
- L'exécutable embarque [vgamepad](https://github.com/yannbouteiller/vgamepad) (MIT) avec la bibliothèque ViGEmClient ([Nefarius](https://github.com/nefarius/ViGEmClient), MIT), Python (licence PSF) et Tcl/Tk (licence de type BSD). Il est construit avec [PyInstaller](https://pyinstaller.org).
