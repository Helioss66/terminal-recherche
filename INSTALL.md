# Installer le terminal sur ton PC

Le terminal est un site web qui tourne sur ton ordinateur. Un serveur Python lit les
donnees SEC, Banque mondiale, FRED, CNBC et gold-api, puis affiche les cinq ecrans.

## 1. Il te faut

- Windows 10 ou 11, ou macOS, ou Linux.
- Internet : les chiffres sont lus en direct.
- Rien d'autre. Node.js n'est pas necessaire : l'interface est deja compilee
  dans `frontend/dist`.

## 2. Windows : un seul double-clic

1. Decompresse `terminal-recherche.zip` ou tu veux, par exemple dans `C:\Terminal`.
2. Double-clique `installer.bat`.
3. L'installateur fait tout :
   - il trouve Python, et l'installe avec `winget` s'il manque (environ 2 minutes) ;
   - il cree l'environnement Python dans `.venv` et installe les dependances ;
   - il pose un raccourci **Terminal** sur le Bureau et dans le menu Demarrer,
     avec l'icone `Terminal.ico` ;
   - il demarre le serveur et ouvre http://127.0.0.1:3000.

Ensuite, double-clique l'icone **Terminal** pour demarrer. Garde la fenetre noire
ouverte pendant que tu utilises le terminal. Ferme-la pour l'arreter.

Si `winget` manque ou si l'installation de Python echoue, installe Python 3.12
depuis https://www.python.org/downloads/ en cochant **Add python.exe to PATH**,
puis relance `installer.bat`.

## 3. macOS et Linux

1. Decompresse le fichier.
2. Dans le dossier : `chmod +x start.sh` puis `./start.sh`
3. La premiere fois, il cree l'environnement et installe les dependances
   (environ 1 minute). Le navigateur s'ouvre ensuite sur http://127.0.0.1:3000.

## 4. Email SEC (dans `.env`)

La SEC exige un contact dans chaque requete. Le fichier `.env` est deja rempli avec
ton email. Pour le changer, ouvre `.env` avec le Bloc-notes :

```
SEC_CONTACT_EMAIL=ton.email@example.com
```

## 5. Installer comme application (fenetre sans barre d'adresse)

Le terminal est une application web installable : il a un nom, des icones et un
service worker. Chrome et Edge proposent donc de l'installer.

1. Lance le terminal et ouvre http://127.0.0.1:3000.
2. Installe :
   - **Microsoft Edge** : icone d'installation dans la barre d'adresse, ou menu `...` >
     Applications > **Installer ce site en tant qu'application**.
   - **Google Chrome** : icone d'installation dans la barre d'adresse, ou menu `...` >
     Enregistrer et partager > **Installer la page en tant qu'application**.
3. Donne le nom **Terminal** et valide.

Tu obtiens une icone dans le menu Demarrer et sur le bureau, et une fenetre sans barre
d'adresse. L'application garde ses ecrans ouverts d'une session a l'autre.

Le site doit quand etre servi par le serveur local : lance l'icone **Terminal**
(ou `start.bat`) avant de cliquer sur l'application installee.

## 6. Les ecrans

- Ecran 1 : fiche societe.
- Ecran 2 : finances XBRL avec l'heure de publication de chaque chiffre.
- Ecran 3 : PIB des pays et leurs principales entreprises.
- Ecran 4 : indices, changes, Brent, WTI et or.
- Ecran 5 : liste des entreprises consultables, avec leur ticker.

Boutons 1 a 5 ou raccourcis Alt+1 a Alt+5 pour changer d'ecran.
"+ Ecran" ajoute un ecran, "Tout ouvrir" affiche les cinq en meme temps.

## 6 bis. Sur telephone

Le telephone affiche un seul ecran a la fois. Les onglets numerotes 1 a 5, en haut de
page, changent d'ecran. Ils restent visibles pendant le defilement.

Pour avoir l'icone sur l'ecran d'accueil, il faut une adresse https : ouvre-la dans
Chrome, menu `⋮` > **Installer l'application**.

## 6 ter. En ligne, pour le telephone

Adresse publique : https://terminal-recherche.onrender.com

1. Ouvre cette adresse dans Chrome sur le telephone.
2. Menu `⋮` > **Installer l'application** (ou *Ajouter a l'ecran d'accueil*).
3. L'icone **Terminal** apparait avec les autres applications.

Le service gratuit s'endort apres 15 minutes sans visite : la premiere ouverture peut
prendre une minute, les suivantes sont rapides. L'adresse est publique : toute personne
qui l'a peut ouvrir le terminal.

## 7. Si ca ne marche pas

- **"Python n'est pas installe"** : installe Python 3.12 en cochant
  *Add python.exe to PATH*, puis relance `installer.bat`.
- **Le raccourci Terminal ne s'ouvre pas** : lance `start.bat` dans le dossier.
- **Le port 3000 est deja pris** : lance avec `set PORT=3001` puis `start.bat`
  (Windows), ou `PORT=3001 ./start.sh` (macOS et Linux).
- **Les donnees ne s'affichent pas** : verifie ta connexion. Le terminal va chercher
  les chiffres en ligne, il ne les stocke presque pas.
- **Arret** : ferme la fenetre noire, ou Ctrl+C dedans.
