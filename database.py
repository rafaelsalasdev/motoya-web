"""Esquema, semilla y helpers de base de datos para MotoYa.

Stack: SQLite (incluido en Python 3.12). Sin dependencias externas.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "motoya.db"
DISTANCE_FILE = BASE_DIR / "zone_distances.json"

# Distancias reales por carretera (km) medidas con OSRM / OpenStreetMap.
# Se usan para calcular la tarifa por bandas de distancia.
with DISTANCE_FILE.open(encoding="utf-8") as _f:
    DISTANCES_KM = json.load(_f)

# Zonas reales de Trinidad, Beni (barrios, puertos y puntos de referencia).
# Tarifa por distancia real: Bs 7 (<=3 km), 11 (<=7 km), 15 (<=15 km), 19 (>15 km).
ZONE_DATA = [
    # Nivel 0 — centro y puntos de referencia
    ("Centro", 0),
    ("Terminal de Buses", 0),
    ("Hospital Germán Bush", 0),
    ("Universidad UABJB", 0),
    # Nivel 1 — barrios cercanos
    ("Ballivián", 1),
    ("Loma Suárez", 1),
    ("Barrio Paititi", 1),
    ("Copacabana", 1),
    ("Condominio El Dorado", 1),
    ("Las Palmas", 1),
    # Nivel 2 — barrios periféricos
    ("San Lorenzo", 2),
    ("Puerto Almacén", 2),
    ("Villa Vecinal", 2),
    ("Mangalito del Río de la Bomba", 2),
    ("Pompeya", 2),
    # Nivel 3 — puertos y zonas alejadas
    ("Puerto Ballivián", 3),
    ("Puerto Varador", 3),
    ("Puerto Geralda", 3),
    ("Casarabe", 3),
    ("Aeropuerto T. J. Henrich", 3),
]

ZONES = [name for name, _ in ZONE_DATA]
ZONE_LEVELS = dict(ZONE_DATA)

# Bandas de distancia real por carretera -> tarifa en bolivianos.
FARE_BANDS = (
    (3.0, 7.0),
    (7.0, 11.0),
    (15.0, 15.0),
    (float("inf"), 19.0),
)
MAX_FARE = 20.0

DRIVERS = [
    {
        "name": "Juan Mamani",
        "phone": "77123456",
        "plate": "8ABC123",
        "photo": "juan.svg",
        "rating": 4.8,
        "verified": 1,
        "plan": "pro",
        "zone": "Centro",
    },
    {
        "name": "Rosa Cuéllar",
        "phone": "77234567",
        "plate": "9XYZ456",
        "photo": "rosa.svg",
        "rating": 4.9,
        "verified": 1,
        "plan": "pro",
        "zone": "Ballivián",
    },
    {
        "name": "Luis Pérez",
        "phone": "77345678",
        "plate": "7DEF890",
        "photo": "luis.svg",
        "rating": 4.5,
        "verified": 0,
        "plan": "basic",
        "zone": "Las Palmas",
    },
    {
        "name": "Ana Suárez",
        "phone": "77456789",
        "plate": "6GHI123",
        "photo": "ana.svg",
        "rating": 4.7,
        "verified": 1,
        "plan": "pro",
        "zone": "Loma Suárez",
    },
    {
        "name": "Carlos Vargas",
        "phone": "77567890",
        "plate": "5JKL456",
        "photo": "carlos.svg",
        "rating": 4.2,
        "verified": 0,
        "plan": "basic",
        "zone": "Puerto Ballivián",
    },
]

USERS = [
    ("pasajero1", "demo123", "passenger", "María Rojas", None),
    ("juan", "demo123", "driver", "Juan Mamani", 1),
    ("rosa", "demo123", "driver", "Rosa Cuéllar", 2),
    ("luis", "demo123", "driver", "Luis Pérez", 3),
    ("ana", "demo123", "driver", "Ana Suárez", 4),
    ("carlos", "demo123", "driver", "Carlos Vargas", 5),
    ("admin", "demo123", "admin", "Administración MotoYa", None),
]

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS conductors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    plate TEXT NOT NULL,
    photo_url TEXT NOT NULL,
    rating REAL NOT NULL DEFAULT 5.0,
    verified INTEGER NOT NULL DEFAULT 0,
    plan TEXT NOT NULL DEFAULT 'basic' CHECK (plan IN ('basic', 'pro')),
    zone TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('passenger', 'driver', 'admin')),
    display_name TEXT NOT NULL,
    conductor_id INTEGER,
    FOREIGN KEY (conductor_id) REFERENCES conductors(id)
);

CREATE TABLE IF NOT EXISTS zones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS fares (
    origin_zone TEXT NOT NULL,
    destination_zone TEXT NOT NULL,
    price REAL NOT NULL,
    PRIMARY KEY (origin_zone, destination_zone)
);

CREATE TABLE IF NOT EXISTS rides (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    passenger_id INTEGER NOT NULL,
    conductor_id INTEGER,
    origin_zone TEXT NOT NULL,
    destination_zone TEXT NOT NULL,
    fare REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'confirmed', 'completed', 'rated', 'cancelled')),
    created_at TEXT NOT NULL,
    confirmed_at TEXT,
    completed_at TEXT,
    whatsapp_url TEXT,
    FOREIGN KEY (passenger_id) REFERENCES users(id),
    FOREIGN KEY (conductor_id) REFERENCES conductors(id)
);

CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ride_id INTEGER UNIQUE NOT NULL,
    stars INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
    comment TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (ride_id) REFERENCES rides(id)
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conductor_id INTEGER NOT NULL,
    weekly_price REAL NOT NULL,
    paid_at TEXT NOT NULL,
    FOREIGN KEY (conductor_id) REFERENCES conductors(id)
);

CREATE INDEX IF NOT EXISTS idx_rides_passenger ON rides(passenger_id);
CREATE INDEX IF NOT EXISTS idx_rides_conductor ON rides(conductor_id);
CREATE INDEX IF NOT EXISTS idx_rides_status ON rides(status);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fare_for(origin: str, destination: str) -> float:
    """Tarifa según distancia real por carretera entre las dos zonas.

    Bandas: Bs 7 hasta 3 km, Bs 11 hasta 7 km, Bs 15 hasta 15 km y Bs 19
    para distancias mayores. Si algún par no tiene distancia medida, se usa
    la diferencia de niveles como respaldo.
    """
    if origin not in ZONE_LEVELS or destination not in ZONE_LEVELS:
        raise ValueError("Zona no válida")
    distance = DISTANCES_KM.get(origin, {}).get(destination)
    if distance is None:
        distance = abs(ZONE_LEVELS[origin] - ZONE_LEVELS[destination]) * 4.0
    for limit, price in FARE_BANDS:
        if distance <= limit:
            return min(price, MAX_FARE)
    return MAX_FARE


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def seed(conn: sqlite3.Connection) -> None:
    """Siembra y migra datos sin borrar viajes existentes (idempotente)."""
    # Renombramientos y destinos absorbidos: se migran viajes y conductores.
    renames = {
        "Hospital Regional": "Hospital Germán Bush",
        "Villa Victoria": "Villa Vecinal",
        "La Villa": "Villa Vecinal",
        "Mamoré": "Las Palmas",
    }
    for old, new in renames.items():
        conn.execute(
            "UPDATE rides SET origin_zone = ? WHERE origin_zone = ?", (new, old))
        conn.execute(
            "UPDATE rides SET destination_zone = ? WHERE destination_zone = ?",
            (new, old),
        )
        conn.execute(
            "UPDATE conductors SET zone = ? WHERE zone = ?", (new, old))

    # Quita del catálogo las zonas que ya no están y sus tarifas.
    obsolete = [row[0] for row in conn.execute("SELECT name FROM zones")
                if row[0] not in ZONE_LEVELS]
    for name in obsolete:
        conn.execute(
            "DELETE FROM fares WHERE origin_zone = ? OR destination_zone = ?",
            (name, name),
        )
        conn.execute("DELETE FROM zones WHERE name = ?", (name,))

    existing = {row[0] for row in conn.execute("SELECT name FROM zones")}
    missing = [(name,) for name in ZONES if name not in existing]
    if missing:
        conn.executemany("INSERT OR IGNORE INTO zones(name) VALUES (?)", missing)

    # Recalcula toda la matriz de tarifas con la fórmula por nivel.
    fares = [(o, d, fare_for(o, d)) for o in ZONES for d in ZONES]
    conn.executemany(
        """INSERT INTO fares(origin_zone, destination_zone, price)
           VALUES (?, ?, ?)
           ON CONFLICT(origin_zone, destination_zone)
           DO UPDATE SET price = excluded.price""",
        fares,
    )

    if conn.execute("SELECT COUNT(*) FROM conductors").fetchone()[0] == 0:
        for driver in DRIVERS:
            conn.execute(
                """INSERT INTO conductors
                   (name, phone, plate, photo_url, rating, verified, plan, zone)
                   VALUES (:name, :phone, :plate, :photo, :rating,
                           :verified, :plan, :zone)""",
                {
                    "name": driver["name"],
                    "phone": driver["phone"],
                    "plate": driver["plate"],
                    "photo": f"/avatars/{driver['photo']}",
                    "rating": driver["rating"],
                    "verified": driver["verified"],
                    "plan": driver["plan"],
                    "zone": driver["zone"],
                },
            )

    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        for username, password, role, display_name, conductor_id in USERS:
            conn.execute(
                """INSERT INTO users
                   (username, password, role, display_name, conductor_id)
                   VALUES (?, ?, ?, ?, ?)""",
                (username, password, role, display_name, conductor_id),
            )

    if conn.execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0] == 0:
        for cid in (1, 2, 4):
            conn.execute(
                """INSERT INTO subscriptions(conductor_id, weekly_price, paid_at)
                   VALUES (?, ?, ?)""",
                (cid, 10.0, now()),
            )

    # Tres viajes históricos para que las métricas tengan datos reales de piloto.
    if conn.execute("SELECT COUNT(*) FROM rides").fetchone()[0] == 0:
        passenger_id = conn.execute(
            "SELECT id FROM users WHERE username = 'pasajero1'"
        ).fetchone()[0]
        historical = [
            ("Centro", "Centro", 1, 5, "Excelente, muy rápido"),
            ("Ballivián", "Centro", 2, 5, "Conductor muy seguro"),
            ("Loma Suárez", "Centro", 4, 4, "Llegó a tiempo"),
        ]
        for origin, destination, conductor_id, stars, comment in historical:
            fare = fare_for(origin, destination)
            created = now()
            cur = conn.execute(
                """INSERT INTO rides
                   (passenger_id, conductor_id, origin_zone, destination_zone,
                    fare, status, created_at, confirmed_at, completed_at)
                   VALUES (?, ?, ?, ?, ?, 'rated', ?, ?, ?)""",
                (passenger_id, conductor_id, origin, destination, fare,
                 created, created, created),
            )
            conn.execute(
                """INSERT INTO ratings(ride_id, stars, comment, created_at)
                   VALUES (?, ?, ?, ?)""",
                (cur.lastrowid, stars, comment, created),
            )

    conn.commit()


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        seed(conn)


if __name__ == "__main__":
    init_db()
    print(f"Base de datos lista en: {DB_PATH} ({len(ZONES)} zonas)")
