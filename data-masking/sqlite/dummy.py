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
