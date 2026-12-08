import os
import ssl

import pg8000.dbapi


def connecter():
    contexte = ssl.create_default_context()
    contexte.check_hostname = False
    contexte.verify_mode = ssl.CERT_NONE
    return pg8000.dbapi.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        ssl_context=contexte,
        timeout=15,
    )


if __name__ == "__main__":
    conn = connecter()
    cur = conn.cursor()
    cur.execute("SELECT version()")
    print("Connexion réussie :", cur.fetchone()[0])
    conn.close()