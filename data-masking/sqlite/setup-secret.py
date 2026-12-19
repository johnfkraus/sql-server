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
