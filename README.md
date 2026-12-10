# CodeAlpha_DataRedundancyRemoval

Data redundancy removal system backed by a cloud database. Task 1 of the CodeAlpha Cloud Computing internship.

**Demo video:** `https://lnkd.in/p/dPmAKuZZ`

## Overview

Before a new record is added to the database, the system checks it against the existing data, classifies it, and appends only unique and verified entries. Redundant records are rejected and logged with the reason.

The system was demonstrated on a **PostgreSQL database hosted on AWS RDS** (region `eu-west-3`, Paris), and falls back to a local SQLite file when no cloud configuration is present. The same code and the same tests run on both. The cloud database was a temporary demo instance: it was deleted after the demonstration, and the video and screenshots show it running.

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

The demo database was created with the AWS CLI, in region `eu-west-3`. Replace the placeholders with your own values. The password is typed without echo and never written in a file.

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

The security group only allows port 5432 from a single IP address.

### Cleanup

The demo resources were deleted after the demonstration, to avoid unnecessary costs:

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
Ahmed Benalli -> redondante
```

Generate the test dataset and measure accuracy:

```bash
python generer_donnees.py
python evaluer.py
```

Compare row-by-row and batch processing (can take several minutes on a remote database):

```bash
python evaluer.py --comparer
```

Run the automated tests:

```bash
python -m pytest -v
```

The tests always use a temporary local SQLite database, even if the cloud variables are set, so they never write to a cloud database.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `KeyError: 'DB_HOST'` in `test_cloud.py` | The environment variables are not defined in this terminal | Set the four `DB_` variables again |
| `Base utilisée : SQLite (local)` when the cloud was expected | `DB_HOST` is not defined, so the system silently uses SQLite | Set the variables, then run again |
| `Can't create a connection ... timeout` | The public IP address changed and is no longer allowed by the security group | Add the new IP with `authorize-security-group-ingress`, then remove the old one with `revoke-security-group-ingress` |
| `password authentication failed` | Wrong password | Retype it, or reset it with `aws rds modify-db-instance --master-user-password` |
| `database "contacts" does not exist` | The initial database name was not set at creation | Use `DB_NAME=postgres` |

## Evaluation

The test dataset contains 100 contacts, each with its expected answer:

- 30 new contacts
- 30 redundant contacts written differently (case, spaces, phone format)
- 20 redundant contacts with a typo in the name
- 20 false positives (same name, different email and phone)

The system classifies all 100 contacts correctly, on SQLite and on PostgreSQL: 50 contacts are stored and 50 duplicates are rejected and logged. The automated tests pass.

This dataset is synthetic and built around the system's rules, so real-world data may give lower accuracy.

## Security

- All SQL queries are parameterized, which prevents SQL injection. The only dynamic table name is checked against a fixed list.
- Credentials are read from environment variables and never stored in the repository.
- The database firewall only accepted connections from one IP address.
- The connection to PostgreSQL is encrypted with TLS.

## Limitations

- Two different people with the same name and the same phone number would be flagged as redundant.
- The name similarity threshold is `0.85` (`SEUIL_SIMILARITE` in `validation.py`) and may need tuning on real data.
- Each new contact is compared with all existing contacts. This is fine for thousands of records, but a larger database would need an index or a blocking strategy to narrow the candidates.
- The TLS connection is encrypted but the server certificate is not verified.
- On PostgreSQL, each statement runs in its own transaction (autocommit). Batch inserts are grouped by blocks of 200 rows.

## Possible improvements

- Verify the server certificate with the AWS RDS certificate bundle (`global-bundle.pem`), instead of only encrypting the connection.
- Add a blocking strategy (for example a normalized-name column with an index) so that similarity checks scale to large tables.
- Script the whole infrastructure (database, firewall, cleanup) in a single reproducible file.
- Add a confidence score to the classification, and a review queue for uncertain cases.

## Roadmap

- [x] Local SQLite database with a unique constraint
- [x] Normalization and hashing
- [x] Validation and classification (new, redundant, false positive)
- [x] Test dataset, accuracy evaluation and pytest tests
- [x] Migration to a cloud database (AWS RDS PostgreSQL)
- [x] Efficiency: autocommit, batch processing and timing measurement
- [x] Project explanation video
- [x] Deletion of the cloud demo resources

## Screenshots

| | |
|---|---|
| AWS RDS database available | ![RDS](screenshots/03-rds-available.png) |
| Successful connection | ![Connection](screenshots/04-connection.png) |
| Evaluation on the cloud database | ![Evaluation](screenshots/05-evaluation-cloud.png) |
| Database content | ![Content](screenshots/06-database-content.png) |
| Automated tests | ![Tests](screenshots/07-tests.png) |
| Row by row vs batch | ![Benchmark](screenshots/08-benchmark.png) |

## Author

CodeAlpha Cloud Computing Internship, Task 1.