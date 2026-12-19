# data masking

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

To safely move data from your **Secret** environment to your **Unclassified** MS SQL Server environment while protecting the relationship between real corporations and US city field offices, you should use **keyed deterministic masking (HMAC-SHA256) with domain separation**.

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