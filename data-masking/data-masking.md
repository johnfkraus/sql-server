To protect the real-world relationship between a corporation and a field office while maintaining referential integrity and testability in an unclassified environment, you should use **keyed deterministic masking (HMAC-SHA256)** combined with **domain-separated surrogate mapping**.

If you only mask the IDs using the *same* secret key across both tables, someone with access to the real entity lists could still infer the relationship by analyzing cardinality (e.g., knowing which field office has the most corporations) or matching patterns. By using **different secret keys** for Field Offices and Corporations—and replacing real names with synthetic ones—you break the ability to correlate real-world identities while ensuring your `friends` table joins remain 100% consistent.

### How It Works
1. **Separate Secret Keys:** Use `KEY_FIELD_OFFICE` for field offices and `KEY_CORPORATION` for corporations (stored securely in the classified environment).
2. **Deterministic Hashing (HMAC):** Passing the same real `uniqueid` through HMAC with the same key always produces the exact same masked ID.
3. **Preserving Relationship Changes:** When a corporation moves from Field Office A to Field Office B in the classified environment, re-running the masking script generates the *same* masked Corporation ID and the *same* masked Field Office B ID, allowing you to test the application's change functionality seamlessly.

---

### 1. Python Masking Script (Sample Data + Logic)

This script creates sample classified data, applies deterministic masking with domain separation, simulates a relationship change, and outputs SQL-ready data for your unclassified environment.

```python
import hmac
import hashlib
import sqlite3

# --- CONFIGURATION (Keep these secret in the classified environment) ---
KEY_OFFICE = b"classified_secret_key_for_offices_2026"
KEY_CORP = b"classified_secret_key_for_corps_2026"

def deterministic_mask_id(real_id: int, secret_key: bytes, prefix: str) -> str:
    """Generates a deterministic, irreversible masked ID using HMAC-SHA256."""
    message = str(real_id).encode('utf-8')
    digest = hmac.new(secret_key, message, hashlib.sha256).hexdigest()
    # Take the first 10 hex characters and add a prefix for readability
    return f"{prefix}_{digest[:10].upper()}"

def mask_office_name(masked_id: str) -> str:
    """Replaces real US city names with deterministic synthetic names."""
    return f"Field_Office_{masked_id[-4:]}"

def mask_corp_name(masked_id: str) -> str:
    """Replaces real corporation names with deterministic synthetic names."""
    return f"Corp_{masked_id[-4:]}"

# --- 1. SAMPLE CLASSIFIED DATA ---
classified_offices = [
    (101, "Chicago"),
    (102, "Denver"),
    (103, "Atlanta")
]

classified_corps = [
    (5001, "Acme Corp"),
    (5002, "Globex Inc"),
    (5003, "Soylent Corp")
]

# Initial state: (corp_id, office_id, effective_date)
classified_friends_t1 = [
    (5001, 101, "2026-01-01"), # Acme -> Chicago
    (5002, 102, "2026-01-01"), # Globex -> Denver
    (5003, 101, "2026-01-01")  # Soylent -> Chicago
]

# Updated state (Simulating a change): Acme moves from Chicago (101) to Atlanta (103)
classified_friends_t2 = [
    (5001, 103, "2026-06-01"), # Acme -> Atlanta (CHANGED)
    (5002, 102, "2026-01-01"), # Globex -> Denver
    (5003, 101, "2026-01-01")  # Soylent -> Chicago
]

# --- 2. MASKING PIPELINE ---
def transform_dataset(offices, corps, friends):
    masked_offices = []
    office_map = {}
    for oid, city in offices:
        m_id = deterministic_mask_id(oid, KEY_OFFICE, "FO")
        office_map[oid] = m_id
        masked_offices.append((m_id, mask_office_name(m_id)))

    masked_corps = []
    corp_map = {}
    for cid, cname in corps:
        m_id = deterministic_mask_id(cid, KEY_CORP, "CORP")
        corp_map[cid] = m_id
        masked_corps.append((m_id, mask_corp_name(m_id)))

    masked_friends = []
    for cid, oid, eff_date in friends:
        # Look up the deterministic masked IDs to preserve referential integrity
        masked_friends.append((corp_map[cid], office_map[oid], eff_date))

    return masked_offices, masked_corps, masked_friends

m_offices, m_corps, m_friends_t1 = transform_dataset(
    classified_offices, classified_corps, classified_friends_t1
)
_, _, m_friends_t2 = transform_dataset(
    classified_offices, classified_corps, classified_friends_t2
)

# --- 3. LOAD INTO UNCLASSIFIED SQL DATABASE (SQLite for demo) ---
conn = sqlite3.connect(":memory:")
cursor = conn.cursor()

cursor.execute("CREATE TABLE field_offices (office_id TEXT PRIMARY KEY, office_name TEXT)")
cursor.execute("CREATE TABLE corporations (corp_id TEXT PRIMARY KEY, corp_name TEXT)")
cursor.execute("""
    CREATE TABLE friends (
        corp_id TEXT,
        office_id TEXT,
        effective_date TEXT,
        FOREIGN KEY(corp_id) REFERENCES corporations(corp_id),
        FOREIGN KEY(office_id) REFERENCES field_offices(office_id)
    )
""")

cursor.executemany("INSERT INTO field_offices VALUES (?, ?)", m_offices)
cursor.executemany("INSERT INTO corporations VALUES (?, ?)", m_corps)
cursor.executemany("INSERT INTO friends VALUES (?, ?, ?)", m_friends_t1)

print("--- UNCLASSIFIED STATE 1 (Initial Load) ---")
for row in cursor.execute("""
    SELECT c.corp_name, c.corp_id, o.office_name, o.office_id, f.effective_date
    FROM friends f
    JOIN corporations c ON f.corp_id = c.corp_id
    JOIN field_offices o ON f.office_id = o.office_id
"""):
    print(row)

# Simulate applying the update in unclassified
cursor.execute("DELETE FROM friends")
cursor.executemany("INSERT INTO friends VALUES (?, ?, ?)", m_friends_t2)

print("\n--- UNCLASSIFIED STATE 2 (After Relationship Change) ---")
for row in cursor.execute("""
    SELECT c.corp_name, c.corp_id, o.office_name, o.office_id, f.effective_date
    FROM friends f
    JOIN corporations c ON f.corp_id = c.corp_id
    JOIN field_offices o ON f.office_id = o.office_id
"""):
    print(row)
```

---

### 2. SQL Schema & Verification Queries

In your unclassified SQL database (PostgreSQL, SQL Server, Oracle, etc.), you can enforce the exact same foreign keys and run automated verification queries to ensure the application's change logic works.

#### Schema Setup
```sql
CREATE TABLE field_offices (
    office_id VARCHAR(20) PRIMARY KEY,
    office_name VARCHAR(100) NOT NULL
);

CREATE TABLE corporations (
    corp_id VARCHAR(20) PRIMARY KEY,
    corp_name VARCHAR(100) NOT NULL
);

CREATE TABLE friends (
    corp_id VARCHAR(20) NOT NULL,
    office_id VARCHAR(20) NOT NULL,
    effective_date DATE NOT NULL,
    PRIMARY KEY (corp_id, effective_date),
    FOREIGN KEY (corp_id) REFERENCES corporations(corp_id),
    FOREIGN KEY (office_id) REFERENCES field_offices(office_id)
);
```

#### Testing Referential Integrity & Changes in Unclassified
When you push a new batch of masked `friends` data (State 2) to test your application's update functionality, you can run a comparison query between a staging table (`friends_new`) and the current table (`friends`) to verify the exact delta:

```sql
-- Verify which corporations changed their assigned Field Office
SELECT 
    old_f.corp_id,
    old_f.office_id AS previous_office_id,
    new_f.office_id AS new_office_id,
    new_f.effective_date
FROM friends old_f
JOIN friends_new new_f ON old_f.corp_id = new_f.corp_id
WHERE old_f.office_id <> new_f.office_id;
```

### Security Note on Cardinality Inference
Even with masked names and IDs, if one specific real-world Field Office (e.g., New York or DC) handles 400 of the 1,500 corporations while every other office handles ~15, an analyst in the unclassified environment could guess which masked ID represents that major city just by running `SELECT office_id, COUNT(*) FROM friends GROUP BY office_id`. If the distribution of corporations per field office is heavily skewed and sensitive, consider adding a few synthetic "dummy" corporations to smaller offices in the unclassified dataset—strictly for testing—so the counts are closer together.