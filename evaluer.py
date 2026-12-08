import csv
import sys
import time

import database
from database import init_db, reinitialiser_base, compter
from validation import traiter_contact, traiter_lot


def lire_lignes(fichier):
    with open(fichier, newline="", encoding="utf-8") as f:
        return [
            (l["nom"], l["email"], l["telephone"], l["attendu"])
            for l in csv.DictReader(f)
        ]


def ligne_par_ligne(lignes):
    return [traiter_contact(nom, email, tel) for nom, email, tel, _ in lignes]


def par_lot(lignes):
    return traiter_lot([(nom, email, tel) for nom, email, tel, _ in lignes])


def mesurer(methode, lignes):
    reinitialiser_base()
    debut = time.perf_counter()
    statuts = methode(lignes)
    return statuts, time.perf_counter() - debut


def evaluer(fichier="donnees_test.csv", comparer=False):
    init_db()
    lignes = lire_lignes(fichier)
    print("Base utilisée :", database.decrire_base())
    print("Lignes à traiter :", len(lignes))
    print()

    if comparer:
        statuts_1, duree_1 = mesurer(ligne_par_ligne, lignes)
        print("Ligne par ligne : {:.2f} s".format(duree_1))
    statuts_2, duree_2 = mesurer(par_lot, lignes)
    print("Par lot : {:.2f} s".format(duree_2))
    if comparer:
        if duree_2 > 0:
            print("Gain de vitesse : x{:.1f}".format(duree_1 / duree_2))
        print("Résultats identiques :", "oui" if statuts_1 == statuts_2 else "NON")
    print()

    attendus = [attendu for _, _, _, attendu in lignes]
    corrects = sum(1 for s, a in zip(statuts_2, attendus) if s == a)
    print("Précision globale : {:.1f} %".format(100 * corrects / len(lignes)))
    for categorie in ["nouvelle", "redondante", "faux_positif"]:
        total = attendus.count(categorie)
        justes = sum(1 for s, a in zip(statuts_2, attendus) if s == a == categorie)
        print(categorie, ":", justes, "/", total)
    print()
    print("Contacts en base :", compter("contacts"))
    print("Rejets enregistrés :", compter("rejets"))

    erreurs = [
        (ligne[0], ligne[3], obtenu)
        for ligne, obtenu in zip(lignes, statuts_2)
        if ligne[3] != obtenu
    ]
    if erreurs:
        print()
        print("Erreurs :")
        for nom, attendu, obtenu in erreurs:
            print(" -", nom.strip(), "| attendu :", attendu, "| obtenu :", obtenu)


if __name__ == "__main__":
    evaluer(comparer="--comparer" in sys.argv)