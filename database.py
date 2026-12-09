import atexit
import os
import sqlite3
import ssl
from contextlib import contextmanager

DB_NAME = "contacts.db"
BACKEND = "postgres" if os.environ.get("DB_HOST") else "sqlite"

_connexion_pg = None

    # Part: Database connection and management

def _ouvrir_postgres():
    import pg8000.dbapi

    contexte = ssl.create_default_context()
    contexte.check_hostname = False
    contexte.verify_mode = ssl.CERT_NONE
    conn = pg8000.dbapi.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        ssl_context=contexte,
        timeout=15,
    )
    conn.autocommit = True
    return conn


@contextmanager
def connexion():
    global _connexion_pg
    if BACKEND == "postgres":
        if _connexion_pg is None:
            _connexion_pg = _ouvrir_postgres()
        conn = _connexion_pg
        fermer_apres = False
    else:
        conn = sqlite3.connect(DB_NAME)
        fermer_apres = True
    try:
        yield conn
        if BACKEND == "sqlite":
            conn.commit()
    except Exception:
        if BACKEND == "sqlite":
            conn.rollback()
        raise
    finally:
        if fermer_apres:
            conn.close()


def fermer():
    global _connexion_pg
    if _connexion_pg is not None:
        _connexion_pg.close()
        _connexion_pg = None


atexit.register(fermer)


def _executer(conn, requete, params=()):
    if BACKEND == "postgres":
        requete = requete.replace("?", "%s")
    curseur = conn.cursor()
    curseur.execute(requete, params)
    return curseur

    # Part: Database description and initialization

def decrire_base():
    if BACKEND == "postgres":
        return "PostgreSQL (cloud)"
    return "SQLite (local)"


def init_db():
    cle = "SERIAL PRIMARY KEY" if BACKEND == "postgres" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with connexion() as conn:
        _executer(
            conn,
            f"""
            CREATE TABLE IF NOT EXISTS contacts (
                id {cle},
                nom TEXT NOT NULL,
                email TEXT NOT NULL,
                telephone TEXT,
                hash TEXT NOT NULL UNIQUE
            )
            """,
        )
        _executer(
            conn,
            f"""
            CREATE TABLE IF NOT EXISTS rejets (
                id {cle},
                nom TEXT,
                email TEXT,
                telephone TEXT,
                raison TEXT
            )
            """,
        )


def reinitialiser_base():
    with connexion() as conn:
        _executer(conn, "DROP TABLE IF EXISTS rejets")
        _executer(conn, "DROP TABLE IF EXISTS contacts")
    init_db()


    # Part: Database operations

def inserer_contact(nom, email, telephone, hash_value):
    with connexion() as conn:
        curseur = _executer(
            conn,
            "INSERT INTO contacts (nom, email, telephone, hash) "
            "VALUES (?, ?, ?, ?) ON CONFLICT (hash) DO NOTHING",
            (nom, email, telephone, hash_value),
        )
        return curseur.rowcount == 1


def hash_existe(hash_value):
    with connexion() as conn:
        curseur = _executer(conn, "SELECT 1 FROM contacts WHERE hash = ?", (hash_value,))
        return curseur.fetchone() is not None


def lister_contacts():
    with connexion() as conn:
        curseur = _executer(conn, "SELECT nom, email, telephone FROM contacts")
        return curseur.fetchall()


def enregistrer_rejet(nom, email, telephone, raison):
    with connexion() as conn:
        _executer(
            conn,
            "INSERT INTO rejets (nom, email, telephone, raison) VALUES (?, ?, ?, ?)",
            (nom, email, telephone, raison),
        )


def compter(table):
    if table not in ("contacts", "rejets"):
        raise ValueError(table)
    with connexion() as conn:
        return _executer(conn, f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def lister_hashes():
    with connexion() as conn:
        curseur = _executer(conn, "SELECT hash FROM contacts")
        return {ligne[0] for ligne in curseur.fetchall()}


def _inserer_par_blocs(debut_requete, nb_colonnes, lignes, fin_requete="", taille_bloc=200):
    for debut in range(0, len(lignes), taille_bloc):
        bloc = lignes[debut:debut + taille_bloc]
        marques = ", ".join(["(" + ", ".join(["?"] * nb_colonnes) + ")"] * len(bloc))
        parametres = [valeur for ligne in bloc for valeur in ligne]
        with connexion() as conn:
            _executer(conn, debut_requete + " " + marques + " " + fin_requete, parametres)


def inserer_lot(lignes):
    _inserer_par_blocs(
        "INSERT INTO contacts (nom, email, telephone, hash) VALUES",
        4,
        lignes,
        "ON CONFLICT (hash) DO NOTHING",
    )


def enregistrer_rejets_lot(lignes):
    _inserer_par_blocs(
        "INSERT INTO rejets (nom, email, telephone, raison) VALUES",
        4,
        lignes,
    )



    # Part: Tests

if __name__ == "__main__":
    init_db()
    print("Base utilisée :", decrire_base())
    print("Contacts :", compter("contacts"))
    print("Rejets :", compter("rejets"))