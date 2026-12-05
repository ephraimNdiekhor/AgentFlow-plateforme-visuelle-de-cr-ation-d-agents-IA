# Tool01 (Excel) et Tool02 (fichiers)

Fabriques : `fabrique_excel(config, journal=None)` et `fabrique_fs(config, journal=None)`, dans
`agentflow/tools/`. `config` est un objet (modèle Pydantic) ou un dict avec `root`, `allow_write`,
`human_review` et, pour Tool02, `extensions` et `allow_delete`. `journal` reçoit un dict par appel :
`fonction`, `arguments`, `duree_ms`, `statut`, `resultat` (le moteur y ajoute workflow et exécution).

Chaque outil d'écriture porte `metadata={"ecrit": True, "validation_humaine": human_review}`.
Les erreurs reviennent en texte `Erreur : …`, jamais en exception. Seule la fabrique lève
`ValueError` si le dossier racine est absent ou inexistant (erreur de configuration du bloc).

## Lancer les tests

```bash
cd backend
pip install -r requirements-tools.txt
python -m pytest tests/tools -q
```

## Hypothèses à valider par le groupe

1. Tout segment `..` est refusé, même s'il retombe dans la racine (`archives/../x.txt`).
2. Les chemins absolus (POSIX, Windows, `~`) sont refusés ; les liens symboliques qui sortent de la
   racine aussi, et `fs_lister` ne les montre pas.
3. Tool01 n'accepte que `.xlsx` (un `.xlsm` perdrait ses macros), 20 Mo au plus par classeur.
4. `excel_ecrire_cellules` refuse les formules (texte commençant par `=`) : le sujet demande que les
   calculs se fassent en Python ou par le modèle, et cela évite l'injection de formules.
   Au plus 5 000 cellules par appel. L'écriture garde les formules déjà présentes.
5. `excel_ecrire_cellules` et `excel_ajouter_feuille` exigent un classeur existant ;
   `excel_creer_classeur` refuse d'écraser et crée les dossiers parents.
6. Lecture : 500 lignes et 100 colonnes au plus, avec un champ `tronque` qui le signale.
7. Tool02 : extensions par défaut `.txt .csv .md .json .xlsx` si le bloc n'en donne pas.
   `fs_lister` masque les fichiers cachés et ceux d'extension non autorisée (et le dit), 200 entrées au plus.
8. `fs_lire_texte` est limité à 20 Ko et refuse les formats binaires (renvoie vers Tool01) ;
   `fs_ecrire_texte` remplace le fichier s'il existe, refuse les formats binaires, 1 Mo au plus,
   et exige que le dossier parent existe.
9. `fs_deplacer` n'écrase jamais ; si la destination est un dossier existant, la source y est rangée.
10. `fs_supprimer` n'est exposé que si `allow_write` et `allow_delete` sont cochés ; fichiers seulement.
11. Les écritures sont atomiques (fichier temporaire puis remplacement).
12. Les messages renvoyés au modèle ne contiennent que des chemins relatifs à la racine.
