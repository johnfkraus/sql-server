# data masking

Using VS Code, MS SQL Server running on Docker Desktop, Conda dev.

docker exec -it sqlserver /bin/bash


docker exec sqlserver /opt/mssql-tools18/bin/sqlcmd \
  -S localhost -U SA -P 'YourStr0ngP@ss123' -C \
  -Q "SELECT @@VERSION AS Version, name FROM sys.databases;"

SERVER = "localhost,1433"  # Note the comma before 1433 for ODBC
DATABASE = "Unclassified_TestDB"
DRIVER = "{ODBC Driver 18 for SQL Server}"
USERNAME = "SA"
PASSWORD = "YourStr0ngP@ss123"

CONN_STR = (
    f"DRIVER={DRIVER};"
    f"SERVER={SERVER};"
    f"DATABASE={DATABASE};"
    f"UID={USERNAME};"
    f"PWD={PASSWORD};"
    f"Encrypt=yes;"
    f"TrustServerCertificate=yes;"
)



## Prompt

I am a database administrator using MS SQL Server.  I develop in two environments.  One environment is unclassified, the other is secret.  I have data in tables in the secret environment that I want to protect.

But I need to develop and test in the unclassified environment.
I need to somehow use the secret data in the unclassified environment for development and testing

The primary table I want to protect is one that associates the name of a corporation with a field office.
Field offices are identified by the name of the US city where they are located.  There are about 65 field offices and about 1500 corporations.

Field offices are identified by the name of the US city where they are located.
 There are about 65 field offices and about 1500 corporations.

Corporations and field offices have uniqueid numbers.
Let's call the association "friends".  Friends relationships may change from tim
e to time.  I want to be able to test the applicaiton's change functionality.

I want to use deterministic masking in the unclassified environment to maintain relation integrity and test if the data is correct and if the application is working.  In unclass, I will want to test whether friends table shows the correct association between field office and corporation.
I don't want the relationship between a real company and a field office to be revealed in the unclassified environment.
Can you show me how to use deterministic masking in the unclassified environment?  I can use Python and SQL.  I need code as some sample data to demonstrate, please


### Gemini:

To safely move data from your **Secret** environment to your **Unclassified** MS SQL Server environment while protecting the relationship between real corporations and US city field offices, you should use **keyed deterministic masking (HMAC-SHA256) with domain separation**.

- HMAC-SHA256 (Hash-based Message Authentication Code using SHA-256) combines a secret key, a message, and the SHA-256 hash function to produce a 256-bit (32-byte) tag that verifies both authenticity and integrity. It does not encrypt the message—anyone without the key can still read the payload, but they can't forge or tamper with a valid signature.


The core principle is simple: you run a masking script inside the **Secret** environment *before* exporting anything to Unclassified. By using **separate secret keys** for corporations and field offices, you guarantee that:

1. Real names and IDs never leave the Secret environment.
2. Foreign keys (`corp_id`, `office_id`) remain 100% consistent across tables and across time.
3. When a relationship changes in Secret (State 1 → State 2), re-running the pipeline outputs the **exact same masked IDs**, allowing you to test your application's `UPDATE`/`MERGE` logic in Unclassified.

---

### 1. Python Masking Pipeline (Run in Secret Environment)

This script simulates your Secret tables, applies HMAC-SHA256 deterministic masking with separate keys, simulates a relationship change in the `friends` table, and generates ready-to-run **MS SQL Server (T-SQL)** `INSERT` statements for your Unclassified environment.

```python
import hmac
import hashlib

# --- CONFIGURATION (Store securely in Secret environment only) ---
KEY_OFFICE = b"secret_env_key_field_offices_v1"
KEY_CORP = b"secret_env_key_corporations_v1"

def mask_id(real_id: int, secret_key: bytes, prefix: str) -> str:
    """Produces a deterministic, irreversible masked ID using HMAC-SHA256."""
    digest = hmac.new(secret_key, str(real_id).encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{prefix}_{digest[:10].upper()}"

def mask_name(masked_id: str, label: str) -> str:
    """Creates a synthetic display name derived from the masked ID."""
    return f"{label}_{masked_id[-4:]}"

# --- 1. SAMPLE SECRET DATA ---
secret_offices = [
    (101, "Chicago"),
    (102, "Denver"),
    (103, "Atlanta"),
]

secret_corps = [
    (5001, "Acme Corp"),
    (5002, "Globex Inc"),
    (5003, "Soylent Corp"),
]

# State 1: Initial associations (corp_id, office_id, effective_date)
secret_friends_t1 = [
    (5001, 101, "2026-01-01"),  # Acme -> Chicago
    (5002, 102, "2026-01-01"),  # Globex -> Denver
    (5003, 101, "2026-01-01"),  # Soylent -> Chicago
]

# State 2: Relationship change (Acme moves from Chicago to Atlanta)
secret_friends_t2 = [
    (5001, 103, "2026-06-01"),  # Acme -> Atlanta (CHANGED)
    (5002, 102, "2026-01-01"),  # Globex -> Denver
    (5003, 101, "2026-01-01"),  # Soylent -> Chicago
]

# --- 2. DETERMINISTIC MASKING FUNCTION ---
def mask_dataset(offices, corps, friends):
    office_map = {oid: mask_id(oid, KEY_OFFICE, "FO") for oid, _ in offices}
    corp_map = {cid: mask_id(cid, KEY_CORP, "CORP") for cid, _ in corps}

    masked_offices = [(m_id, mask_name(m_id, "FieldOffice")) for m_id in office_map.values()]
    masked_corps = [(m_id, mask_name(m_id, "Company")) for m_id in corp_map.values()]
    masked_friends = [(corp_map[cid], office_map[oid], eff_date) for cid, oid, eff_date in friends]

    return masked_offices, masked_corps, masked_friends

m_offices, m_corps, m_friends_t1 = mask_dataset(secret_offices, secret_corps, secret_friends_t1)

_, _, m_friends_t2 = mask_dataset(secret_offices, secret_corps, secret_friends_t2)

# --- 3. GENERATE T-SQL OUTPUT FOR UNCLASSIFIED SQL SERVER ---
def print_tsql_inserts(table_name, columns, rows):
    cols = ", ".join(columns)
    for row in rows:
        vals = ", ".join(f"'{v}'" for v in row)
        print(f"INSERT INTO {table_name} ({cols}) VALUES ({vals});")

print("-- === UNCLASSIFIED INITIAL LOAD (STATE 1) ===")
print_tsql_inserts("dbo.FieldOffices", ["OfficeID", "OfficeName"], m_offices)
print_tsql_inserts("dbo.Corporations", ["CorpID", "CorpName"], m_corps)
print_tsql_inserts("dbo.Friends", ["CorpID", "OfficeID", "EffectiveDate"], m_friends_t1)

print("\n-- === UNCLASSIFIED STAGING LOAD (STATE 2 - AFTER CHANGE) ===")
print_tsql_inserts("dbo.Friends_Staging", ["CorpID", "OfficeID", "EffectiveDate"], m_friends_t2)
```

---

### 2. MS SQL Server (T-SQL) Schema & Change Verification

In your **Unclassified** MS SQL Server instance, set up your tables with strict foreign key constraints to prove referential integrity, plus a staging table to test your application's update functionality.

```sql
-- 1. Create Unclassified Tables
CREATE TABLE dbo.FieldOffices (
    OfficeID   VARCHAR(20)  NOT NULL PRIMARY KEY,
    OfficeName VARCHAR(100) NOT NULL
);

CREATE TABLE dbo.Corporations (
    CorpID   VARCHAR(20)  NOT NULL PRIMARY KEY,
    CorpName VARCHAR(100) NOT NULL
);

CREATE TABLE dbo.Friends (
    CorpID        VARCHAR(20) NOT NULL,
    OfficeID      VARCHAR(20) NOT NULL,
    EffectiveDate DATE        NOT NULL,
    CONSTRAINT PK_Friends PRIMARY KEY (CorpID),
    CONSTRAINT FK_Friends_Corp   FOREIGN KEY (CorpID)   REFERENCES dbo.Corporations(CorpID),
    CONSTRAINT FK_Friends_Office FOREIGN KEY (OfficeID) REFERENCES dbo.FieldOffices(OfficeID)
);

-- Staging table for testing incoming relationship changes
CREATE TABLE dbo.Friends_Staging (
    CorpID        VARCHAR(20) NOT NULL,
    OfficeID      VARCHAR(20) NOT NULL,
    EffectiveDate DATE        NOT NULL
);
GO
```

*(Paste and execute the `INSERT` statements generated by the Python script above.)*

#### Testing Change Detection in Unclassified
Once State 1 is in `dbo.Friends` and State 2 is in `dbo.Friends_Staging`, run a query to verify that **only** the moved corporation is flagged as changed, and then apply the update:

```sql
-- 2. Verify the exact relationship change(s) before updating
SELECT
    f.CorpID,
    c.CorpName,
    f.OfficeID     AS OldOfficeID,
    s.OfficeID     AS NewOfficeID,
    s.EffectiveDate
FROM dbo.Friends f
INNER JOIN dbo.Friends_Staging s ON f.CorpID = s.CorpID
INNER JOIN dbo.Corporations c    ON f.CorpID = c.CorpID
WHERE f.OfficeID <> s.OfficeID;

-- 3. Apply the change using MERGE (simulating your app's update routine)
MERGE dbo.Friends AS target
USING dbo.Friends_Staging AS source
ON target.CorpID = source.CorpID
WHEN MATCHED AND target.OfficeID <> source.OfficeID THEN
    UPDATE SET
        target.OfficeID = source.OfficeID,
        target.EffectiveDate = source.EffectiveDate;
```

---

### 3. DBA Security Checklist (Secret → Unclassified)
* **Never export the mapping table or keys.** Keep `KEY_OFFICE` and `KEY_CORP` strictly in the Secret environment (e.g., an encrypted config or vault).
* **Use separate keys per entity.** Using distinct keys for `FieldOffices` and `Corporations` prevents cross-table correlation.
* **Watch for cardinality leaks.** With ~65 field offices and ~1,500 corporations, a major hub (like NYC or DC) might have far more corporations than a smaller city. Even with masked names, running `SELECT OfficeID, COUNT(*) FROM dbo.Friends GROUP BY OfficeID` in Unclassified could let someone guess which masked ID corresponds to a major city. If those counts are sensitive, pad the smaller offices with deterministic synthetic dummy corporations.




To execute the generated T-SQL directly against **MS SQL Server** from Python, use the **`pyodbc`** library. It connects natively to SQL Server using Windows Authentication or SQL Authentication, handles parameterized batch inserts (`fast_executemany`), and wraps everything in clean transactions so a failed load rolls back automatically.

### Prerequisites
Install the driver package in your Python environment:
```bash
pip install pyodbc
```
You also need the **ODBC Driver 17 or 18 for SQL Server** installed on the machine running the script.

---

### Script 1: Create Schema & Load Masked Data (State 1 & State 2)
This script combines the deterministic masking logic with `pyodbc` to create the tables in your **Unclassified** MS SQL Server database, load the initial baseline (`State 1`), and load the updated staging data (`State 2`).

```python
import hashlib
import hmac
import pyodbc

# --- 1. DATABASE CONNECTION CONFIG (Unclassified SQL Server) ---
SERVER = r"YOUR_SERVER_NAME\INSTANCE"   # e.g., localhost\SQLEXPRESS
DATABASE = "Unclassified_TestDB"
DRIVER = "{ODBC Driver 18 for SQL Server}"

# Use Trusted_Connection=yes for Windows Auth, or swap for UID/PWD
CONN_STR = (
    f"DRIVER={DRIVER};"
    f"SERVER={SERVER};"
    f"DATABASE={DATABASE};"
    f"Trusted_Connection=yes;"
    f"Encrypt=yes;"
    f"TrustServerCertificate=yes;"
)

# --- 2. MASKING CONFIG (Keep secret in Secret environment) ---
KEY_OFFICE = b"secret_env_key_field_offices_v1"
KEY_CORP = b"secret_env_key_corporations_v1"

def mask_id(real_id: int, secret_key: bytes, prefix: str) -> str:
    digest = hmac.new(secret_key, str(real_id).encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{prefix}_{digest[:10].upper()}"

def mask_name(masked_id: str, label: str) -> str:
    return f"{label}_{masked_id[-4:]}"

# --- 3. SAMPLE SECRET DATA ---
secret_offices = [
    (101, "Chicago"),
    (102, "Denver"),
    (103, "Atlanta"),
]

secret_corps = [
    (5001, "Acme Corp"),
    (5002, "Globex Inc"),
    (5003, "Soylent Corp"),
]

secret_friends_t1 = [
    (5001, 101, "2026-01-01"),
    (5002, 102, "2026-01-01"),
    (5003, 101, "2026-01-01"),
]

secret_friends_t2 = [
    (5001, 103, "2026-06-01"),  # Moved from Chicago (101) to Atlanta (103)
    (5002, 102, "2026-01-01"),
    (5003, 101, "2026-01-01"),
]

def mask_dataset(offices, corps, friends):
    office_map = {oid: mask_id(oid, KEY_OFFICE, "FO") for oid, _ in offices}
    corp_map = {cid: mask_id(cid, KEY_CORP, "CORP") for cid, _ in corps}

    m_offices = [(m_id, mask_name(m_id, "FieldOffice")) for m_id in office_map.values()]
    m_corps = [(m_id, mask_name(m_id, "Company")) for m_id in corp_map.values()]
    m_friends = [(corp_map[cid], office_map[oid], eff) for cid, oid, eff in friends]
    return m_offices, m_corps, m_friends

m_offices, m_corps, m_friends_t1 = mask_dataset(secret_offices, secret_corps, secret_friends_t1)
_, _, m_friends_t2 = mask_dataset(secret_offices, secret_corps, secret_friends_t2)

# --- 4. EXECUTE SCHEMA & BULK LOAD ---
schema_sql = """
IF OBJECT_ID('dbo.Friends_Staging', 'U') IS NOT NULL DROP TABLE dbo.Friends_Staging;
IF OBJECT_ID('dbo.Friends', 'U') IS NOT NULL DROP TABLE dbo.Friends;
IF OBJECT_ID('dbo.Corporations', 'U') IS NOT NULL DROP TABLE dbo.Corporations;
IF OBJECT_ID('dbo.FieldOffices', 'U') IS NOT NULL DROP TABLE dbo.FieldOffices;

CREATE TABLE dbo.FieldOffices (
    OfficeID   VARCHAR(20)  NOT NULL PRIMARY KEY,
    OfficeName VARCHAR(100) NOT NULL
);

CREATE TABLE dbo.Corporations (
    CorpID   VARCHAR(20)  NOT NULL PRIMARY KEY,
    CorpName VARCHAR(100) NOT NULL
);

CREATE TABLE dbo.Friends (
    CorpID        VARCHAR(20) NOT NULL,
    OfficeID      VARCHAR(20) NOT NULL,
    EffectiveDate DATE        NOT NULL,
    CONSTRAINT PK_Friends PRIMARY KEY (CorpID),
    CONSTRAINT FK_Friends_Corp   FOREIGN KEY (CorpID)   REFERENCES dbo.Corporations(CorpID),
    CONSTRAINT FK_Friends_Office FOREIGN KEY (OfficeID) REFERENCES dbo.FieldOffices(OfficeID)
);

CREATE TABLE dbo.Friends_Staging (
    CorpID        VARCHAR(20) NOT NULL,
    OfficeID      VARCHAR(20) NOT NULL,
    EffectiveDate DATE        NOT NULL
);
"""

with pyodbc.connect(CONN_STR, autocommit=False) as conn:
    cursor = conn.cursor()
    try:
        # Execute schema creation
        cursor.execute(schema_sql)

        # Enable fast bulk inserts for larger datasets (e.g., 1,500+ corps)
        cursor.fast_executemany = True

        cursor.executemany(
            "INSERT INTO dbo.FieldOffices (OfficeID, OfficeName) VALUES (?, ?)",
            m_offices
        )
        cursor.executemany(
            "INSERT INTO dbo.Corporations (CorpID, CorpName) VALUES (?, ?)",
            m_corps
        )
        cursor.executemany(
            "INSERT INTO dbo.Friends (CorpID, OfficeID, EffectiveDate) VALUES (?, ?, ?)",
            m_friends_t1
        )
        cursor.executemany(
            "INSERT INTO dbo.Friends_Staging (CorpID, OfficeID, EffectiveDate) VALUES (?, ?, ?)",
            m_friends_t2
        )

        conn.commit()
        print("Schema created and masked datasets loaded successfully.")
    except Exception as e:
        conn.rollback()
        print(f"Error occurred, transaction rolled back: {e}")
        raise
```

---

### Script 2: Run Change Detection & `MERGE` in MS SQL Server
Once `dbo.Friends` and `dbo.Friends_Staging` are populated, use this script to verify which masked relationships changed and apply the `MERGE` statement.

```python
import pyodbc

CONN_STR = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    r"SERVER=YOUR_SERVER_NAME\INSTANCE;"
    "DATABASE=Unclassified_TestDB;"
    "Trusted_Connection=yes;"
    "Encrypt=yes;"
    "TrustServerCertificate=yes;"
)

detect_changes_sql = """
SELECT
    f.CorpID,
    c.CorpName,
    f.OfficeID     AS OldOfficeID,
    s.OfficeID     AS NewOfficeID,
    s.EffectiveDate
FROM dbo.Friends f
INNER JOIN dbo.Friends_Staging s ON f.CorpID = s.CorpID
INNER JOIN dbo.Corporations c    ON f.CorpID = c.CorpID
WHERE f.OfficeID <> s.OfficeID;
"""

merge_sql = """
MERGE dbo.Friends AS target
USING dbo.Friends_Staging AS source
ON target.CorpID = source.CorpID
WHEN MATCHED AND target.OfficeID <> source.OfficeID THEN
    UPDATE SET
        target.OfficeID = source.OfficeID,
        target.EffectiveDate = source.EffectiveDate;
"""

with pyodbc.connect(CONN_STR, autocommit=False) as conn:
    cursor = conn.cursor()

    # 1. Inspect pending changes
    print("--- Pending Relationship Changes ---")
    cursor.execute(detect_changes_sql)
    rows = cursor.fetchall()
    for row in rows:
        print(
            f"Corp: {row.CorpName} ({row.CorpID}) | "
            f"{row.OldOfficeID} -> {row.NewOfficeID} | "
            f"Effective: {row.EffectiveDate}"
        )

    # 2. Apply MERGE if changes exist
    if rows:
        cursor.execute(merge_sql)
        print(f"\nMERGE applied. Rows updated: {cursor.rowcount}")
        conn.commit()
    else:
        print("\nNo changes detected.")
```

---

### Script 3: Execute Any External `.sql` File (Generated by Other Python Code)
If your masking pipeline writes `.sql` script files containing `GO` batch separators (standard in SSMS), `pyodbc` cannot execute `GO` directly. Use this helper script to split the file on `GO` and run each batch sequentially inside a transaction.

```python
import re
import pyodbc

CONN_STR = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    r"SERVER=YOUR_SERVER_NAME\INSTANCE;"
    "DATABASE=Unclassified_TestDB;"
    "Trusted_Connection=yes;"
    "Encrypt=yes;"
    "TrustServerCertificate=yes;"
)

def execute_sql_file(filepath: str, conn_str: str) -> None:
    with open(filepath, "r", encoding="utf-8") as f:
        sql_script = f.read()

    # Split on standalone 'GO' batch separators (case-insensitive)
    batches = re.split(r"(?im)^\s*GO\s*$", sql_script)

    with pyodbc.connect(conn_str, autocommit=False) as conn:
        cursor = conn.cursor()
        try:
            for idx, batch in enumerate(batches, start=1):
                cleaned = batch.strip()
                if not cleaned:
                    continue
                cursor.execute(cleaned)
                print(f"Executed batch {idx} successfully.")
            conn.commit()
            print(f"Finished executing '{filepath}'.")
        except Exception as e:
            conn.rollback()
            print(f"Failed on batch {idx}, rolled back: {e}")
            raise

if __name__ == "__main__":
    execute_sql_file("generated_masked_load.sql", CONN_STR)
```

### Quick Operational Notes
* **Authentication:** If you use SQL Server Authentication instead of Windows Auth, replace `Trusted_Connection=yes;` with `UID=your_user;PWD=your_password;`.
* **Performance:** `cursor.fast_executemany = True` sends parameterized arrays in bulk rather than one round-trip per row, which handles 1,500+ corporations in milliseconds.