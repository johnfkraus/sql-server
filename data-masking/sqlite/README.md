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



## Yes, show me how to modify the Python script to add synthetic dummy records or flatten the distribution so field office sizes can't be guessed in the unclassified environment.


To prevent an analyst in the unclassified environment from guessing which masked `office_id` represents a major city (like New York or DC) based on corporation count, you can **pad the distribution** with synthetic "dummy" corporations.

The trick is to make the dummy records **indistinguishable** from the masked real records in both ID format and naming convention, while keeping them **deterministic** so they don't break your referential integrity or falsely trigger "new record" alerts when you test State 1 → State 2 updates.

### Strategy: Deterministic Padding to a Target Floor
1. **Find the Maximum (or Target) Count:** Count how many real corporations are assigned to each field office (e.g., if Office A has 40, Office B has 5, and Office C has 2, set your target floor to 40—or `max_count + random_buffer` so even the max size isn't exact).
2. **Generate Dummy IDs with a Separate Seed:** Instead of passing a real integer ID to `deterministic_mask_id()`, pass a synthetic string key like `f"DUMMY_{office_id}_{index}"` using your `KEY_CORP` secret. Because it uses the exact same HMAC-SHA256 function and prefix (`CORP_`), dummy IDs look identical to real masked IDs.
3. **Keep Them Consistent Across States:** Generate the dummy corporations for the *initial* distribution (State 1), and carry those same dummy relationships over into State 2 (unless you specifically want to test dummy changes). That way, when your application runs a delta check between State 1 and State 2, **only the real masked relationship changes show up**.

---

### Updated Python Script with Distribution Flattening

```python
import hmac
import hashlib
from collections import Counter
import sqlite3

# --- CONFIGURATION (Keep secret in classified environment) ---
KEY_OFFICE = b"classified_secret_key_for_offices_2026"
KEY_CORP = b"classified_secret_key_for_corps_2026"

def deterministic_mask_id(raw_value: str | int, secret_key: bytes, prefix: str) -> str:
    """Generates a deterministic, irreversible masked ID using HMAC-SHA256."""
    message = str(raw_value).encode('utf-8')
    digest = hmac.new(secret_key, message, hashlib.sha256).hexdigest()
    return f"{prefix}_{digest[:10].upper()}"

def mask_office_name(masked_id: str) -> str:
    return f"Field_Office_{masked_id[-4:]}"

def mask_corp_name(masked_id: str) -> str:
    return f"Corp_{masked_id[-4:]}"

# --- 1. SAMPLE CLASSIFIED DATA (Skewed distribution) ---
classified_offices = [
    (101, "New York"), # Heavy office: 4 corps
    (102, "Denver"),   # Medium office: 1 corp
    (103, "Boise")     # Small office: 0 corps initially
]

classified_corps = [
    (5001, "Acme Corp"),
    (5002, "Globex Inc"),
    (5003, "Soylent Corp"),
    (5004, "Initech"),
    (5005, "Umbrella Corp"),
]

# State 1: Skewed heavily toward New York (101)
classified_friends_t1 = [
    (5001, 101, "2026-01-01"),
    (5002, 101, "2026-01-01"),
    (5003, 101, "2026-01-01"),
    (5004, 101, "2026-01-01"),
    (5005, 102, "2026-01-01"),
]

# State 2: Acme (5001) moves from New York (101) to Boise (103)
classified_friends_t2 = [
    (5001, 103, "2026-06-01"), # CHANGED
    (5002, 101, "2026-01-01"),
    (5003, 101, "2026-01-01"),
    (5004, 101, "2026-01-01"),
    (5005, 102, "2026-01-01"),
]

# --- 2. MASKING + FLATTENING PIPELINE ---
def generate_flattened_baseline(offices, corps, friends_t1, target_per_office=None):
    """Masks real entities and pads smaller offices with synthetic dummy corps."""
    office_map = {oid: deterministic_mask_id(oid, KEY_OFFICE, "FO") for oid, _ in offices}
    corp_map = {cid: deterministic_mask_id(cid, KEY_CORP, "CORP") for cid, _ in corps}

    masked_offices = [(m_id, mask_office_name(m_id)) for m_id in office_map.values()]
    masked_corps = [(m_id, mask_corp_name(m_id)) for m_id in corp_map.values()]
    
    # Count real corps per office in State 1
    office_counts = Counter(oid for _, oid, _ in friends_t1)
    
    # Default target = largest real office count (e.g., 4)
    if target_per_office is None:
        target_per_office = max(office_counts.values(), default=0)

    # Generate deterministic dummy corps & links to flatten the distribution
    dummy_corps = []
    dummy_friends = []
    
    for oid, _ in offices:
        current_count = office_counts.get(oid, 0)
        needed = target_per_office - current_count
        m_office_id = office_map[oid]
        
        for i in range(needed):
            # Deterministic seed ensures dummy IDs stay identical on re-runs
            dummy_seed = f"SYNTH_DUMMY_{oid}_{i}"
            m_dummy_corp_id = deterministic_mask_id(dummy_seed, KEY_CORP, "CORP")
            
            dummy_corps.append((m_dummy_corp_id, mask_corp_name(m_dummy_corp_id)))
            dummy_friends.append((m_dummy_corp_id, m_office_id, "2026-01-01"))

    return (
        office_map,
        corp_map,
        masked_offices,
        masked_corps + dummy_corps,
        dummy_friends,
    )

def apply_friends_masking(friends_data, corp_map, office_map, dummy_friends):
    """Combines masked real friends with the static dummy friends."""
    real_masked = [(corp_map[cid], office_map[oid], eff) for cid, oid, eff in friends_data]
    return real_masked + dummy_friends

# Run baseline generation
office_map, corp_map, m_offices, all_m_corps, dummy_friends = generate_flattened_baseline(
    classified_offices, classified_corps, classified_friends_t1, target_per_office=5
)

m_friends_t1 = apply_friends_masking(classified_friends_t1, corp_map, office_map, dummy_friends)
m_friends_t2 = apply_friends_masking(classified_friends_t2, corp_map, office_map, dummy_friends)

# --- 3. VERIFY IN SQLITE ---
conn = sqlite3.connect(":memory:")
cur = conn.cursor()

cur.execute("CREATE TABLE field_offices (office_id TEXT PRIMARY KEY, office_name TEXT)")
cur.execute("CREATE TABLE corporations (corp_id TEXT PRIMARY KEY, corp_name TEXT)")
cur.execute("CREATE TABLE friends (corp_id TEXT, office_id TEXT, effective_date TEXT)")

cur.executemany("INSERT INTO field_offices VALUES (?, ?)", m_offices)
cur.executemany("INSERT INTO corporations VALUES (?, ?)", all_m_corps)
cur.executemany("INSERT INTO friends VALUES (?, ?, ?)", m_friends_t1)

print("--- STATE 1: Flattened Distribution (Every office has 5 corps) ---")
for row in cur.execute("""
    SELECT o.office_name, o.office_id, COUNT(f.corp_id) AS corp_count
    FROM field_offices o
    LEFT JOIN friends f ON o.office_id = f.office_id
    GROUP BY o.office_id
"""):
    print(row)

# Load State 2 into staging table to verify only the real change triggers
cur.execute("CREATE TABLE friends_t2 (corp_id TEXT, office_id TEXT, effective_date TEXT)")
cur.executemany("INSERT INTO friends_t2 VALUES (?, ?, ?)", m_friends_t2)

print("\n--- DELTA CHECK: Only the real relationship change appears ---")
for row in cur.execute("""
    SELECT t1.corp_id, t1.office_id AS old_office, t2.office_id AS new_office, t2.effective_date
    FROM friends t1
    JOIN friends_t2 t2 ON t1.corp_id = t2.corp_id
    WHERE t1.office_id <> t2.office_id
"""):
    print(row)
```

### Why This Works for Your Unclassified Environment
* **Zero Cardinality Leak:** By setting `target_per_office=5` (in production, set it to the size of your largest real office plus a small buffer), an analyst running `COUNT(*) GROUP BY office_id` sees a completely flat distribution—every single one of the 65 field offices looks identical in size.
* **No Visual Tell:** Because dummy corporations go through the exact same `deterministic_mask_id(..., KEY_CORP, "CORP")` and `mask_corp_name()` functions, there is no `DUMMY_` prefix or sequential ID pattern to give them away.
* **Clean Change Testing:** The `dummy_friends` list is held constant between State 1 and State 2, so your SQL delta query only surfaces the actual real-world movements you want to test.




