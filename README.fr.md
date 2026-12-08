# kb2pad · clavier → manette

kb2pad fait de votre clavier et de votre souris une manette **Xbox 360** ou **PS4 (DualShock 4)** sous Windows. Windows, Steam et les jeux voient une vraie manette branchée. Il sert pour les jeux qui se jouent mieux, ou seulement, à la manette.

[English version](README.md)

## État

Version **0.4.0**, prototype. Testé sous Windows 11 avec un Keychron Q3 HE et le pilote ViGEmBus 1.22.0 : tests unitaires et essais de bout en bout avec de vraies entrées Windows sur l'exécutable compilé, la manette virtuelle relue par XInput, y compris avec le processeur à 100 %. Pas encore essayé dans un vrai jeu.

## Fonctions

- **Mode exclusif** (par défaut) : tant que la manette est active, aucune touche, aucun clic, aucun cran de molette ni mouvement de curseur n'arrive aux programmes, Alt+Tab compris. Pour le jeu, seule la manette existe : clavier et manette ne peuvent jamais se contredire. Une touche de votre choix la coupe.
- **Clavier Hall Effect** (Keychron HE) : la course réelle de chaque touche est lue, de 0 à 1. W à fond et A à moitié donnent une diagonale dosée.
- **Clavier mécanique ordinaire** : chaque touche vaut 0 ou 1 (tout ou rien).
- **Souris = caméra** (stick droit par défaut). Clic droit = LT (viser), clic gauche = RT (tirer), clic molette = R3, molette haut/bas = RB/LB.
- **Souris convertie en vrai déplacement** : kb2pad calcule l'angle demandé par le geste, puis tient le stick exactement le temps qu'il faut au jeu pour tourner d'autant (voir « Comment ça marche »).
- **Courbe du stick du jeu** : linéaire (ou « auto », pour les jeux où l'on peut régler la courbe sur linéaire) ou exponentielle, avec son exposant. kb2pad compense un jeu exponentiel pour que la souris garde sa précision.
- **Accélération de la souris, horizontale et verticale à part** : une valeur de départ pour les petits gestes lents, une limite pour les gestes rapides, et la vitesse à laquelle la limite est atteinte, chacune sur un curseur, avec un graphique en direct.
- **Molette** : chaque cran donne un appui de son bouton (50 ms appuyé, 50 ms relâché), donc le jeu compte chaque cran.
- **Assignation dans les deux sens** : cliquez une touche puis choisissez sa fonction de manette, ou choisissez une fonction puis appuyez sur sa touche ou cliquez-la. Dispositions ISO et ANSI (détection automatique sur Keychron).
- **Vue test en direct** et **terrain d'essai 3D** : une petite scène qui tourne exactement comme un jeu réglé avec vos valeurs, pour vérifier les réglages sans lancer de jeu.
- **Stabilité** : l'appli passe devant les programmes ordinaires (priorité haute, fil d'entrée en temps critique) et suit même avec le processeur à 100 %. Si Windows retire ses crochets d'entrée, un chien de garde les remet en une seconde environ. Les erreurs vont dans un journal au lieu de faire planter l'appli.
- **Sorties toujours actives** : la touche marche/arrêt, Échap maintenue 1,5 s, Ctrl+Alt+Suppr, et la manette se coupe seule quand le jeu auquel elle est liée se ferme ou plante.

## Comment ça marche

1. **Capture.** Les crochets clavier et souris de bas niveau de Windows voient chaque touche, clic, cran de molette et mouvement de curseur avant tout programme. Manette active, kb2pad répond « traité » : rien n'arrive au jeu ni ailleurs. Raw Input donne le mouvement exact de la souris, en points.
2. **Touches analogiques.** Sur un Keychron Hall Effect, kb2pad demande au clavier la course de chaque touche assignée (commandes de lecture seule), dans son propre fil. Les autres claviers sont en tout ou rien.
3. **Souris → stick.** Un geste de souris est un angle, un stick une vitesse de rotation. Avec les DPI de la souris et les centimètres voulus pour un tour, un geste de *n* points demande `n × 360 × 2,54 / (DPI × cm par tour)` degrés. Avec le temps que met le jeu pour un tour stick à fond, le stick tourne à `360 / secondes par tour` degrés par seconde. kb2pad verse l'angle dû en 30 ms environ ; un geste plus rapide que le stick le laisse à fond jusqu'au rattrapage (1 s au plus). La zone morte du jeu est sautée, et une courbe exponentielle d'exposant *k* est annulée en envoyant `vitesse ^ (1/k)`.
4. **Accélération.** Avant cela, les points de souris de chaque tour de boucle sont multipliés par un facteur qui dépend de la vitesse de la souris : le gain va de la valeur de départ à la limite, atteinte à la vitesse choisie, comme le mode gain de Raw Accel. Une souris plus rapide tourne donc toujours plus vite, même si la limite est sous le départ.
5. **Sortie.** Environ 220 fois par seconde, l'état de la manette part vers le pilote ViGEmBus, qui le présente à Windows comme une vraie manette Xbox 360 ou DualShock 4.

## Installation et usage

### Exécutable portable

1. Installez le pilote **ViGEmBus**, qui crée la manette virtuelle. Le bouton « Installer le pilote ViGEmBus… » de l'appli télécharge la version officielle 1.22.0 (Nefarius), vérifie son empreinte SHA-256, puis lance l'installation. Windows demande l'accès administrateur.
2. Téléchargez `kb2pad.exe` depuis la [dernière version](https://github.com/extrapirattaz/kb2pad/releases/latest) et lancez-le depuis n'importe quel dossier : pas d'installation, pas besoin de Python.
3. Vérifiez le fichier téléchargé avec l'empreinte SHA-256 publiée avec la version :

```powershell
Get-FileHash .\kb2pad.exe -Algorithm SHA256
```

Survolez un réglage pour voir son explication. Le profil est enregistré dans `%APPDATA%\kb2pad\profile.json`, le journal dans `%APPDATA%\kb2pad\kb2pad.log`.

### Dans un jeu

1. Lancez le jeu, puis appuyez sur **Inser** (touche marche/arrêt) : la manette s'active et se lie à la fenêtre du jeu. Le bouton « Activer la manette » fait de même et se lie à la première fenêtre ouverte ensuite.
2. En mode exclusif (par défaut), tout va à la manette et rien d'autre. Appuyez de nouveau sur **Inser** pour retrouver clavier et souris.
3. La touche marche/arrêt se règle dans l'onglet Manette (« Changer… ») : n'importe quelle touche, ou un bouton latéral de la souris (Souris 4 / Souris 5), avec trois gestes : 1 appui, 2 appuis rapides ou maintenir 0,8 s. Choisissez une touche que le jeu n'utilise pas.
4. Onglet Manette, « Manette active, bloquer » : **tout** (exclusif), **fenêtre liée** (seulement les touches assignées, seulement dans la fenêtre liée ; Alt et Win libèrent tout) ou **rien**.
5. Onglet Souris : indiquez les DPI de la souris (réglés dans son logiciel) et les centimètres pour un tour.
6. Onglet Jeu : chronométrez un tour complet stick à fond dans le jeu et reportez la durée ; réglez la zone morte du jeu et sa courbe. Si le jeu permet de choisir la réponse du stick, choisissez « linéaire » dans le jeu et laissez « Linéaire / auto » ici.
7. Onglet Accélération : départ, limite et « limite atteinte à » pour chaque axe. 1,00 partout = sans accélération.
8. Onglet Jeu, « Terrain d'essai 3D… » : avec les réglages par défaut, 30 cm de souris doivent faire exactement un tour.

**Arrêt d'urgence, toujours actif, impossible à désactiver** : maintenez **Échap 1,5 s**. Ctrl+Alt+Suppr coupe aussi la manette : aucun programme ne peut bloquer cette combinaison. Échap reste réservée à cet usage et ne peut pas devenir la touche marche/arrêt.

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

## Limites connues

- **Mode exclusif** : Alt+Tab, la touche Windows et les clics ne font rien tant que la manette est active. Coupez-la d'abord (touche marche/arrêt), ou passez en mode « fenêtre liée ».
- **Jeux qui lisent la souris en brut** : Windows transmet toujours les mouvements bruts de la souris aux jeux (mesuré le 2026-12-06), même en mode exclusif. Un jeu de tir qui lit la souris directement la voit en plus du stick. Désactivez la souris dans les options du jeu, ou mettez « La souris pilote le stick » sur « aucun ». Le clavier n'a pas ce problème : une touche bloquée est invisible pour tous les jeux.
- **DPI** : kb2pad ne change pas les DPI physiques de la souris (seul le logiciel du fabricant le peut). Indiquez-les dans l'onglet Souris.
- **Conversion souris** : elle suppose que le jeu tourne à une vitesse fixée par le stick, avec la courbe choisie dans l'onglet Jeu. Chronométrez un tour complet dans le jeu et reportez la durée.
- **Lecture analogique** : seules les touches assignées à un stick ou une gâchette sont lues en analogique, à environ 1,2 ms par touche (environ 76 Hz pour 10 touches, mesuré sur un Q3 HE). La boucle de la manette ne l'attend pas : souris, molette et boutons restent vers 220 Hz.
- **Claviers Hall Effect pris en charge** : les Keychron HE dotés du firmware analogique (commande `0xA9`). Les autres claviers fonctionnent en tout ou rien.
- **ViGEmBus** n'est plus maintenu depuis 2023, mais reste le pilote de référence (DS4Windows, Steam).
- L'exécutable n'est pas signé : Windows SmartScreen peut avertir au premier lancement.

## Tests

```powershell
.venv\Scripts\python -m pip install pytest; .venv\Scripts\python -m pytest -q tests
```

Essais de bout en bout avec de vraies entrées (ils déplacent le curseur et envoient des touches à leurs propres fenêtres d'essai : ne touchez pas au PC pendant ce temps). Ajoutez `--stress` pour les lancer avec tous les cœurs du processeur occupés :

```powershell
.venv\Scripts\python tests\e2e\e2e_block.py
```

```powershell
.venv\Scripts\python tests\e2e\e2e_mouse_wheel.py dist\kb2pad.exe
```

Résultats de la 0.4.0 : 32 tests unitaires ; protections 33/33 (34/34 en charge, boucle de la manette à 225 Hz) ; souris et molette sur l'exécutable 16/16, aussi en charge.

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
| `kb2pad/hook.py` | Capture globale clavier et souris, blocage, mouvements bruts, molette, chien de garde des crochets |
| `kb2pad/mapping.py` | État de la manette, souris vers stick, courbe, accélération, appuis de molette, profil |
| `kb2pad/engine.py` | Boucles : entrées, lecture analogique, envoi à la manette ; modes de blocage |
| `kb2pad/vpad.py` | Manette Xbox 360 / DS4 via ViGEmBus |
| `kb2pad/driver.py` | Détection et installation vérifiée du pilote |
| `kb2pad/app.py` | Interface (tkinter) |
| `kb2pad/arena.py` | Terrain d'essai 3D |

## Licence et crédits

Licence MIT, copyright (c) 2026 extrapirattaz (voir [LICENSE](LICENSE)).

kb2pad s'appuie sur des projets open source : [vgamepad](https://github.com/yannbouteiller/vgamepad) (MIT) et [ViGEmClient](https://github.com/nefarius/ViGEmClient) (MIT) pour la manette virtuelle, le pilote [ViGEmBus](https://github.com/nefarius/ViGEmBus) (BSD-3-Clause), Python et Tcl/Tk, [PyInstaller](https://pyinstaller.org) pour l'exécutable. La courbe d'accélération suit le modèle en gain de [Raw Accel](https://github.com/RawAccelOfficial/rawaccel) (MIT). Les commandes de lecture Keychron sont documentées par [lodestone](https://github.com/qt715/lodestone) et [keystick](https://github.com/comus3/keystick), à partir du firmware QMK de Keychron ; kb2pad en a sa propre implémentation. Détails et textes de licence : [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
