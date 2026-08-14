-- A music-store database, similar in structure to the well-known "Chinook" sample DB.
-- 6 tables, connected by foreign keys, which is exactly the kind of complexity
-- that makes "translate English to SQL" a genuinely hard problem worth solving.

CREATE TABLE artists (
    artist_id   INTEGER PRIMARY KEY,
    name        TEXT NOT NULL
);

CREATE TABLE albums (
    album_id    INTEGER PRIMARY KEY,
    title       TEXT NOT NULL,
    artist_id   INTEGER NOT NULL,
    FOREIGN KEY (artist_id) REFERENCES artists(artist_id)
);

CREATE TABLE genres (
    genre_id    INTEGER PRIMARY KEY,
    name        TEXT NOT NULL
);

CREATE TABLE tracks (
    track_id    INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    album_id    INTEGER,
    genre_id    INTEGER,
    unit_price  REAL NOT NULL,
    FOREIGN KEY (album_id) REFERENCES albums(album_id),
    FOREIGN KEY (genre_id) REFERENCES genres(genre_id)
);

CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    first_name  TEXT NOT NULL,
    last_name   TEXT NOT NULL,
    country     TEXT NOT NULL,
    email       TEXT NOT NULL
);

CREATE TABLE invoices (
    invoice_id      INTEGER PRIMARY KEY,
    customer_id     INTEGER NOT NULL,
    invoice_date    TEXT NOT NULL,
    total           REAL NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE invoice_items (
    invoice_item_id INTEGER PRIMARY KEY,
    invoice_id      INTEGER NOT NULL,
    track_id        INTEGER NOT NULL,
    unit_price      REAL NOT NULL,
    quantity        INTEGER NOT NULL,
    FOREIGN KEY (invoice_id) REFERENCES invoices(invoice_id),
    FOREIGN KEY (track_id) REFERENCES tracks(track_id)
);
