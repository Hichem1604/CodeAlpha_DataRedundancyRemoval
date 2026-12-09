# CodeAlpha_DataRedundancyRemoval

Data redundancy removal system backed by a cloud database. Task 1 of the CodeAlpha Cloud Computing internship.

**Demo video:** `https://lnkd.in/p/dPmAKuZZ`

## Overview

Before a new record is added to the database, the system checks it against the existing data, classifies it, and appends only unique and verified entries. Redundant records are rejected and logged with the reason.

The system runs on a **PostgreSQL database hosted on AWS RDS** (region `eu-west-3`, Paris), and falls back to a local SQLite file when no cloud configuration is present. The same code and the same tests run on both.

## How it works

```
New contact -> normalization -> SHA-256 hash -> hash lookup
            -> similarity check -> classification -> insert or reject
```

**Normalization**: names are lowercased and stripped of extra spaces, accents and punctuation. Emails are lowercased. Phone numbers keep digits only. This way, `"  ahmed   BENALI "` and `"Ahmed Benali"` produce the same fingerprint.

**Classification**:

| Status | Meaning | Action |
|---|---|---|
| `nouvelle` (new) | No similar contact exists | Inserted |
| `redondante` (redundant) | Same hash, or a similar name with the same email or phone | Rejected and logged in the `rejets` table |
| `faux_positif` (false positive) | Similar name but different email and phone: a different person | Inserted after verification |

**Two layers of protection against duplicates**: the classification logic above, and a `UNIQUE` constraint on the hash column, so that the database itself refuses an exact duplicate even if the application logic is bypassed.

## Architecture

```
validation.py  ->  database.py  ->  PostgreSQL on AWS RDS   (when DB_HOST is set)
                                 ->  local SQLite file        (otherwise)
```

`database.py` is the only module that talks to the database. It picks the backend from the `DB_HOST` environment variable, adapts the SQL differences (placeholders, auto-increment syntax) and keeps one connection open for the whole run.

## Performance

Every query to a remote database costs several network round trips. Two optimizations reduce this cost:

- **Autocommit** on PostgreSQL, which removes the extra `BEGIN` and `COMMIT` round trips.
- **Batch processing**: existing hashes and contacts are loaded once, new contacts are classified in memory, and the results are written with two grouped `INSERT` statements (200 rows per block). Duplicates inside the same file are also detected.

The `UNIQUE` constraint on `hash` also creates an index, so looking up a fingerprint stays fast.

Measured on AWS RDS (`db.t4g.micro`, `eu-west-3`) from my machine with `python evaluer.py --comparer`:

| Method | Time for 100 contacts |
|---|---|
| Row by row | `<fill in>` s |
| Batch | `<fill in>` s |
| Speed-up | x`<fill in>` |

Both methods give exactly the same classifications. This is checked by `--comparer` and by an automated test.

## Project structure

```
database.py          Database layer: tables, queries, batch inserts, SQLite/PostgreSQL switch
normalisation.py     Normalization and SHA-256 hashing
validation.py        Classification logic, single-contact and batch processing
generer_donnees.py   Generates a 100-contact test dataset (donnees_test.csv)
evaluer.py           Runs the dataset through the system, reports accuracy and timing
test_cloud.py        Checks the connection to the cloud database
test_systeme.py      Automated tests (pytest)
requirements.txt     Dependencies (pytest, pg8000)
```

## Installation

```bash
git clone https://github.com/<your-username>/CodeAlpha_DataRedundancyRemoval.git
cd CodeAlpha_DataRedundancyRemoval
python -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt
```

On macOS/Linux, activate the environment with `source venv/bin/activate`.

## Configuration

**Local mode (SQLite)**: nothing to configure. Without `DB_HOST`, the system uses a local `contacts.db` file. Every program prints which database it uses (`Base utilisée : SQLite (local)` or `PostgreSQL (cloud)`), so a missing configuration is easy to spot.

**Cloud mode (PostgreSQL)**: set these environment variables in the terminal before running the programs. Never write them in a file of the project.

```powershell
$env:DB_HOST='<database-endpoint>'; $env:DB_USER='<user>'; $env:DB_PASSWORD='<password>'; $env:DB_NAME='<database>'
```

```bash
export DB_HOST='<database-endpoint>' DB_USER='<user>' DB_PASSWORD='<password>' DB_NAME='<database>'
```

`DB_PORT` is optional and defaults to `5432`. The variables only exist in the terminal where they are set. Check the connection with:

```bash
python test_cloud.py
```

## Cloud setup (AWS CLI)

The database was created with the AWS CLI, in region `eu-west-3`. Replace the placeholders with your own values. The password is typed without echo and never written in a file.

```bash
MY_IP=<your-public-ip>
SG_ID=$(aws ec2 create-security-group --group-name contacts-db-sg --description "PostgreSQL access" --query GroupId --output text)
aws ec2 authorize-security-group-ingress --group-id "$SG_ID" --protocol tcp --port 5432 --cidr "$MY_IP/32"
read -s -p "Database password: " DB_PASSWORD; echo

aws rds create-db-instance \
  --db-instance-identifier contacts-db \
  --engine postgres \
  --db-instance-class db.t4g.micro \
  --allocated-storage 20 \
  --storage-type gp2 \
  --master-username postgres \
  --master-user-password "$DB_PASSWORD" \
  --db-name contacts \
  --publicly-accessible \
  --vpc-security-group-ids "$SG_ID" \
  --backup-retention-period 1 \
  --no-multi-az

aws rds wait db-instance-available --db-instance-identifier contacts-db
aws rds describe-db-instances --db-instance-identifier contacts-db --query "DBInstances[0].Endpoint.Address" --output text
```

The security group only allows port 5432 from a single IP address. The instance is a temporary demo database, deleted after the demonstration:

```bash
aws rds delete-db-instance --db-instance-identifier contacts-db --skip-final-snapshot --delete-automated-backups
aws rds wait db-instance-deleted --db-instance-identifier contacts-db
aws ec2 delete-security-group --group-name contacts-db-sg
```

## Usage

Run a quick demo:

```bash
python validation.py
```

Expected output:

```
Ahmed Benali -> nouvelle
ahmed   BENALI -> redondante
Ahmed Benali -> faux_positif
Sara Khelifi -> nouvelle
Ahm