"""
Builds sql_agent.db from schema.sql and fills it with sample data.
Run this once: python3 build_db.py
"""
import sqlite3
import random
import os

DB_PATH = "sql_agent.db"

# Wipe any old version so this script is safely re-runnable
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

# 1. Create all tables from schema.sql
with open("schema.sql", "r") as f:
    cur.executescript(f.read())

# 2. Sample data (small "word banks" we recombine to make realistic-looking rows)
ARTIST_NAMES = [
    "The Silver Owls", "Midnight Echo", "Crimson Tide Band", "Neon Static",
    "The Wandering Keys", "Solar Flare", "Velvet Horizon", "Echoes of Dawn",
    "The Brass Lanterns", "Glass Rivers", "Northbound", "The Quiet Riot Kids"
]
GENRES = ["Rock", "Jazz", "Pop", "Classical", "Electronic", "Hip-Hop", "Folk", "Metal"]
ALBUM_ADJ = ["Midnight", "Golden", "Broken", "Electric", "Silent", "Wild", "Distant", "Neon"]
ALBUM_NOUN = ["Horizon", "Skyline", "Memories", "Static", "Voyage", "Echoes", "Tides", "Circuits"]
TRACK_ADJ = ["Falling", "Burning", "Endless", "Hollow", "Radiant", "Fading", "Restless", "Frozen"]
TRACK_NOUN = ["Stars", "Streets", "Nights", "Waves", "Fire", "Rain", "Shadows", "Light"]
COUNTRIES = ["India", "USA", "UK", "Germany", "Canada", "Australia", "France", "Brazil"]
FIRST_NAMES = ["Rahul", "Priya", "James", "Emma", "Wei", "Sofia", "Liam", "Ananya",
               "Noah", "Isabella", "Arjun", "Chloe", "Mateo", "Zara", "Kenji", "Maya"]
LAST_NAMES = ["Sharma", "Smith", "Chen", "Garcia", "Kumar", "Muller", "Silva", "Patel",
              "Nguyen", "Brown", "Reddy", "Dubois", "Kim", "Rossi", "Iyer", "Novak"]

random.seed(42)  # reproducible data every time you run this

# Artists
for i in range(1, len(ARTIST_NAMES) + 1):
    cur.execute("INSERT INTO artists VALUES (?, ?)", (i, ARTIST_NAMES[i - 1]))

# Genres
for i, g in enumerate(GENRES, start=1):
    cur.execute("INSERT INTO genres VALUES (?, ?)", (i, g))

# Albums (2-3 per artist)
album_id = 1
albums = []
for artist_id in range(1, len(ARTIST_NAMES) + 1):
    for _ in range(random.randint(2, 3)):
        title = f"{random.choice(ALBUM_ADJ)} {random.choice(ALBUM_NOUN)}"
        cur.execute("INSERT INTO albums VALUES (?, ?, ?)", (album_id, title, artist_id))
        albums.append(album_id)
        album_id += 1

# Tracks (5-10 per album)
track_id = 1
tracks = []
for a_id in albums:
    for _ in range(random.randint(5, 10)):
        name = f"{random.choice(TRACK_ADJ)} {random.choice(TRACK_NOUN)}"
        genre_id = random.randint(1, len(GENRES))
        price = round(random.choice([0.99, 1.29, 1.49]), 2)
        cur.execute("INSERT INTO tracks VALUES (?, ?, ?, ?, ?)",
                    (track_id, name, a_id, genre_id, price))
        tracks.append((track_id, price))
        track_id += 1

# Customers
n_customers = 40
for cid in range(1, n_customers + 1):
    fn, ln = random.choice(FIRST_NAMES), random.choice(LAST_NAMES)
    country = random.choice(COUNTRIES)
    email = f"{fn.lower()}.{ln.lower()}{cid}@example.com"
    cur.execute("INSERT INTO customers VALUES (?, ?, ?, ?, ?)", (cid, fn, ln, country, email))

# Invoices + invoice_items
invoice_id = 1
invoice_item_id = 1
for cid in range(1, n_customers + 1):
    for _ in range(random.randint(1, 5)):  # each customer has 1-5 invoices
        year = random.choice([2023, 2024, 2025])
        month = random.randint(1, 12)
        day = random.randint(1, 28)
        date_str = f"{year:04d}-{month:02d}-{day:02d}"

        n_items = random.randint(1, 6)
        chosen_tracks = random.sample(tracks, n_items)
        total = 0.0
        items_to_insert = []
        for t_id, price in chosen_tracks:
            qty = random.randint(1, 2)
            items_to_insert.append((invoice_item_id, invoice_id, t_id, price, qty))
            total += price * qty
            invoice_item_id += 1

        cur.execute("INSERT INTO invoices VALUES (?, ?, ?, ?)",
                    (invoice_id, cid, date_str, round(total, 2)))
        cur.executemany("INSERT INTO invoice_items VALUES (?, ?, ?, ?, ?)", items_to_insert)
        invoice_id += 1

conn.commit()

# Quick sanity check
for table in ["artists", "albums", "genres", "tracks", "customers", "invoices", "invoice_items"]:
    count = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"{table}: {count} rows")

conn.close()
print(f"\nDatabase built successfully: {DB_PATH}")
