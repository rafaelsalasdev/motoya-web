"""MotoYa Web: servidor HTTP + API REST + SQLite, sin dependencias externas.

Ejecutar:
    python app.py

Luego abrir http://localhost:8000
"""

from __future__ import annotations

import json
import re
import secrets
import time
import traceback
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse

from database import ZONES, connect, fare_for, init_db, now

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
PORT = 8010  # El 8000 suele estar ocupado por otros proyectos locales.
START_TIME = time.time()

# Sesiones en memoria (prototipo). En producción: store persistente + expiración.
SESSIONS: dict[str, dict] = {}

ROLE_LABELS = {
    "passenger": "Pasajero",
    "driver": "Conductor",
    "admin": "Administración",
}


def public_user(row) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "role_label": ROLE_LABELS.get(row["role"], row["role"]),
        "display_name": row["display_name"],
        "conductor_id": row["conductor_id"],
    }


def public_driver(row, with_phone: bool = False) -> dict:
    data = {
        "id": row["id"],
        "name": row["name"],
        "plate": row["plate"],
        "photo_url": row["photo_url"],
        "rating": round(row["rating"], 2),
        "verified": bool(row["verified"]),
        "plan": row["plan"],
        "zone": row["zone"],
        "active": bool(row["active"]),
    }
    if with_phone:
        data["phone"] = row["phone"]
    return data


def whatsapp_url(phone: str, ride_id: int, origin: str,
                 destination: str, fare: float) -> str:
    text = (
        f"Hola, confirmo mi viaje MotoYa #{ride_id} "
        f"de {origin} a {destination}. Tarifa fija Bs {fare:.1f}. Gracias."
    )
    return f"https://wa.me/591{phone}?text={quote(text)}"


def assign_conductor(conn, origin_zone: str):
    """Prioriza Conductor Pro, verificado y mejor calificado, de la zona de origen."""
    row = conn.execute(
        """SELECT * FROM conductors
           WHERE active = 1 AND zone = ?
           ORDER BY (plan = 'pro') DESC, verified DESC, rating DESC, RANDOM()
           LIMIT 1""",
        (origin_zone,),
    ).fetchone()
    if row is None:
        row = conn.execute(
            """SELECT * FROM conductors
               WHERE active = 1
               ORDER BY (plan = 'pro') DESC, verified DESC, rating DESC, RANDOM()
               LIMIT 1"""
        ).fetchone()
    return row


def fetch_rides(conn, where: str = "1=1", params=()) -> list[dict]:
    rows = conn.execute(
        f"""SELECT r.*, u.display_name AS passenger_name,
                   c.name AS conductor_name, c.plate AS conductor_plate,
                   c.photo_url AS conductor_photo, c.rating AS conductor_rating,
                   c.verified AS conductor_verified, c.plan AS conductor_plan,
                   rt.stars, rt.comment AS rating_comment
            FROM rides r
            JOIN users u ON u.id = r.passenger_id
            LEFT JOIN conductors c ON c.id = r.conductor_id
            LEFT JOIN ratings rt ON rt.ride_id = r.id
            WHERE {where}
            ORDER BY r.id DESC""",
        params,
    ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        item["conductor"] = None
        if r["conductor_id"] is not None:
            item["conductor"] = {
                "id": r["conductor_id"],
                "name": r["conductor_name"],
                "plate": r["conductor_plate"],
                "photo_url": r["conductor_photo"],
                "rating": round(r["conductor_rating"], 2),
                "verified": bool(r["conductor_verified"]),
                "plan": r["conductor_plan"],
            }
        result.append(item)
    return result


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "MotoYaWeb/1.0"

    # ---------- utilidades de respuesta ----------

    def log_message(self, fmt: str, *args) -> None:
        print(f"[MotoYa] {self.address_string()} - {fmt % args}")

    def _send_bytes(self, body: bytes, content_type: str,
                    status: int = 200, extra_headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, payload, status: int = 200,
              headers: dict | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(body, "application/json; charset=utf-8", status, headers)

    def _error(self, message: str, status: int = 400) -> None:
        self._json({"error": message}, status)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError("Cuerpo JSON inválido")
        if not isinstance(data, dict):
            raise ValueError("Se espera un objeto JSON")
        return data

    def _session_token(self) -> str | None:
        raw = self.headers.get("Cookie", "")
        cookie = SimpleCookie()
        try:
            cookie.load(raw)
        except Exception:
            return None
        morsel = cookie.get("motoya_session")
        return morsel.value if morsel else None

    def _user(self, conn):
        token = self._session_token()
        session = SESSIONS.get(token) if token else None
        if not session:
            return None
        return conn.execute(
            "SELECT * FROM users WHERE id = ?", (session["user_id"],)
        ).fetchone()

    def _require(self, conn, roles: tuple[str, ...] | None = None):
        user = self._user(conn)
        if user is None:
            self._error("Debes iniciar sesión", 401)
            return None
        if roles and user["role"] not in roles:
            self._error("No tienes permiso para esta acción", 403)
            return None
        return user

    # ---------- archivos estáticos ----------

    def _serve_static(self, path: str) -> bool:
        if path in ("/", ""):
            relative = "index.html"
        else:
            relative = path.lstrip("/")

        if relative.startswith("avatars/"):
            name = relative.split("/", 1)[1]
            if not re.fullmatch(r"[a-zA-Z0-9_-]+\.svg", name):
                self._error("Recurso no encontrado", 404)
                return True
            target = STATIC_DIR / "avatars" / name
        elif relative in ("index.html", "styles.css", "app.js", "favicon.svg"):
            target = STATIC_DIR / relative
        else:
            return False

        if not target.is_file():
            self._error("Recurso no encontrado", 404)
            return True

        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
        }.get(target.suffix, "application/octet-stream")
        self._send_bytes(target.read_bytes(), content_type)
        return True

    # ---------- GET ----------

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            if not path.startswith("/api/"):
                if self._serve_static(path):
                    return
                self._error("Recurso no encontrado", 404)
                return

            if path == "/api/health":
                self._json({
                    "status": "ok",
                    "uptime_seconds": round(time.time() - START_TIME, 1),
                    "service": "MotoYa Web",
                })
                return

            with connect() as conn:
                if path == "/api/bootstrap":
                    user = self._user(conn)
                    db_zones = {r["name"] for r in conn.execute(
                        "SELECT name FROM zones")}
                    zones = [z for z in ZONES if z in db_zones]
                    fares = [dict(r) for r in conn.execute(
                        "SELECT origin_zone, destination_zone, price FROM fares")]
                    drivers = [public_driver(r) for r in conn.execute(
                        "SELECT * FROM conductors ORDER BY rating DESC, id")]
                    self._json({
                        "user": public_user(user) if user else None,
                        "zones": zones,
                        "fares": fares,
                        "conductors": drivers,
                        "role_labels": ROLE_LABELS,
                    })
                    return

                if path == "/api/zones":
                    db_zones = {r["name"] for r in conn.execute(
                        "SELECT name FROM zones")}
                    self._json({
                        "zones": [z for z in ZONES if z in db_zones],
                        "fares": [dict(r) for r in conn.execute(
                            "SELECT origin_zone, destination_zone, price FROM fares")],
                    })
                    return

                if path == "/api/conductors":
                    user = self._require(conn)
                    if user is None:
                        return
                    with_phone = user["role"] in ("driver", "admin")
                    rows = conn.execute(
                        "SELECT * FROM conductors ORDER BY rating DESC, id")
                    self._json({"conductors": [
                        public_driver(r, with_phone) for r in rows]})
                    return

                if path == "/api/rides":
                    user = self._require(conn)
                    if user is None:
                        return
                    if user["role"] == "passenger":
                        rides = fetch_rides(
                            conn, "r.passenger_id = ?", (user["id"],))
                    elif user["role"] == "driver":
                        rides = fetch_rides(
                            conn, "r.conductor_id = ?", (user["conductor_id"],))
                    else:
                        rides = fetch_rides(conn)
                    self._json({"rides": rides})
                    return

                if path == "/api/admin/metrics":
                    user = self._require(conn, ("admin",))
                    if user is None:
                        return
                    self._json(self._metrics(conn))
                    return

                self._error("Endpoint no encontrado", 404)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self._error("Error interno del servidor", 500)

    def _metrics(self, conn) -> dict:
        def scalar(sql, params=()):
            value = conn.execute(sql, params).fetchone()[0]
            return 0 if value is None else value

        total = scalar("SELECT COUNT(*) FROM rides")
        confirmed = scalar("SELECT COUNT(*) FROM rides WHERE status != 'pending'")
        avg_rating = scalar("SELECT AVG(stars) FROM ratings")
        avg_seconds = scalar(
            """SELECT AVG((julianday(confirmed_at) - julianday(created_at)) * 86400)
               FROM rides WHERE confirmed_at IS NOT NULL"""
        )
        today = scalar(
            "SELECT COUNT(*) FROM rides WHERE date(created_at) = date('now')")
        revenue = scalar(
            """SELECT COALESCE(SUM(weekly_price), 0) FROM subscriptions
               WHERE date(paid_at) >= date('now', '-7 days')"""
        )
        return {
            "total_rides": total,
            "rides_today": today,
            "confirmation_rate": round(confirmed / total * 100, 1) if total else 0,
            "avg_rating": round(avg_rating, 2) if avg_rating else 0,
            "avg_confirm_seconds": round(avg_seconds, 1) if avg_seconds else 0,
            "active_drivers": scalar("SELECT COUNT(*) FROM conductors WHERE active = 1"),
            "verified_drivers": scalar("SELECT COUNT(*) FROM conductors WHERE verified = 1"),
            "pro_drivers": scalar("SELECT COUNT(*) FROM conductors WHERE plan = 'pro'"),
            "weekly_revenue": round(revenue, 2),
            "ratings_count": scalar("SELECT COUNT(*) FROM ratings"),
        }

    # ---------- POST ----------

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            with connect() as conn:
                if path == "/api/login":
                    data = self._read_json()
                    username = str(data.get("username", "")).strip()
                    password = str(data.get("password", ""))
                    user = conn.execute(
                        "SELECT * FROM users WHERE username = ? AND password = ?",
                        (username, password),
                    ).fetchone()
                    if user is None:
                        self._error("Usuario o contraseña incorrectos", 401)
                        return
                    token = secrets.token_urlsafe(32)
                    SESSIONS[token] = {"user_id": user["id"]}
                    self._json(
                        {"user": public_user(user)},
                        headers={
                            "Set-Cookie": (
                                f"motoya_session={token}; Path=/; "
                                "HttpOnly; SameSite=Lax"
                            )
                        },
                    )
                    return

                if path == "/api/logout":
                    token = self._session_token()
                    if token:
                        SESSIONS.pop(token, None)
                    self._json(
                        {"ok": True},
                        headers={
                            "Set-Cookie": (
                                "motoya_session=; Path=/; Max-Age=0; "
                                "HttpOnly; SameSite=Lax"
                            )
                        },
                    )
                    return

                if path == "/api/rides":
                    user = self._require(conn, ("passenger",))
                    if user is None:
                        return
                    data = self._read_json()
                    origin = str(data.get("origin_zone", "")).strip()
                    destination = str(data.get("destination_zone", "")).strip()
                    if origin not in ZONES or destination not in ZONES:
                        self._error("Selecciona zonas válidas de Trinidad")
                        return
                    driver = assign_conductor(conn, origin)
                    if driver is None:
                        self._error("No hay conductores disponibles", 503)
                        return
                    fare = fare_for(origin, destination)
                    created = now()
                    cur = conn.execute(
                        """INSERT INTO rides
                           (passenger_id, conductor_id, origin_zone, destination_zone,
                            fare, status, created_at)
                           VALUES (?, ?, ?, ?, ?, 'pending', ?)""",
                        (user["id"], driver["id"], origin, destination, fare, created),
                    )
                    ride_id = cur.lastrowid
                    conn.execute(
                        "UPDATE rides SET whatsapp_url = ? WHERE id = ?",
                        (whatsapp_url(driver["phone"], ride_id, origin,
                                     destination, fare), ride_id),
                    )
                    conn.commit()
                    ride = fetch_rides(conn, "r.id = ?", (ride_id,))[0]
                    self._json({"ride": ride}, status=201)
                    return

                m = re.fullmatch(r"/api/rides/(\d+)/(confirm|complete|rate)", path)
                if m:
                    ride_id = int(m.group(1))
                    action = m.group(2)
                    user = self._require(conn)
                    if user is None:
                        return
                    ride = conn.execute(
                        "SELECT * FROM rides WHERE id = ?", (ride_id,)
                    ).fetchone()
                    if ride is None:
                        self._error("Viaje no encontrado", 404)
                        return

                    if action == "confirm":
                        allowed = (
                            (user["role"] == "passenger"
                             and ride["passenger_id"] == user["id"])
                            or (user["role"] == "driver"
                                and ride["conductor_id"] == user["conductor_id"])
                            or user["role"] == "admin"
                        )
                        if not allowed:
                            self._error("No tienes permiso para confirmar este viaje", 403)
                            return
                        if ride["status"] != "pending":
                            self._error("El viaje ya fue confirmado", 409)
                            return
                        conn.execute(
                            """UPDATE rides SET status = 'confirmed', confirmed_at = ?
                               WHERE id = ?""",
                            (now(), ride_id),
                        )
                    elif action == "complete":
                        allowed = (
                            user["role"] == "admin"
                            or (user["role"] == "driver"
                                and ride["conductor_id"] == user["conductor_id"])
                            or (user["role"] == "passenger"
                                and ride["passenger_id"] == user["id"])
                        )
                        if not allowed:
                            self._error("No tienes permiso para completar este viaje", 403)
                            return
                        if ride["status"] not in ("pending", "confirmed"):
                            self._error("El viaje ya está finalizado", 409)
                            return
                        conn.execute(
                            """UPDATE rides SET status = 'completed', completed_at = ?
                               WHERE id = ?""",
                            (now(), ride_id),
                        )
                    else:  # rate
                        if user["role"] != "passenger" or ride["passenger_id"] != user["id"]:
                            self._error("Solo el pasajero puede calificar", 403)
                            return
                        if ride["status"] not in ("confirmed", "completed"):
                            self._error("Primero confirma y completa el viaje", 409)
                            return
                        data = self._read_json()
                        try:
                            stars = int(data.get("stars", 0))
                        except (TypeError, ValueError):
                            stars = 0
                        if stars < 1 or stars > 5:
                            self._error("La calificación debe ser entre 1 y 5")
                            return
                        comment = str(data.get("comment", "")).strip()[:300]
                        conn.execute(
                            """INSERT INTO ratings(ride_id, stars, comment, created_at)
                               VALUES (?, ?, ?, ?)
                               ON CONFLICT(ride_id) DO UPDATE SET
                                 stars = excluded.stars,
                                 comment = excluded.comment,
                                 created_at = excluded.created_at""",
                            (ride_id, stars, comment, now()),
                        )
                        conn.execute(
                            "UPDATE rides SET status = 'rated' WHERE id = ?",
                            (ride_id,),
                        )
                        if ride["conductor_id"] is not None:
                            avg = conn.execute(
                                """SELECT AVG(stars) FROM ratings rt
                                   JOIN rides r ON r.id = rt.ride_id
                                   WHERE r.conductor_id = ?""",
                                (ride["conductor_id"],),
                            ).fetchone()[0]
                            conn.execute(
                                "UPDATE conductors SET rating = ? WHERE id = ?",
                                (round(avg, 2), ride["conductor_id"]),
                            )
                    conn.commit()
                    self._json({"ride": fetch_rides(conn, "r.id = ?", (ride_id,))[0]})
                    return

                m = re.fullmatch(r"/api/conductors/(\d+)/(verify|plan)", path)
                if m:
                    cid = int(m.group(1))
                    user = self._require(conn, ("admin",))
                    if user is None:
                        return
                    conductor = conn.execute(
                        "SELECT * FROM conductors WHERE id = ?", (cid,)
                    ).fetchone()
                    if conductor is None:
                        self._error("Conductor no encontrado", 404)
                        return
                    if m.group(2) == "verify":
                        conn.execute(
                            "UPDATE conductors SET verified = 1 WHERE id = ?", (cid,)
                        )
                    else:
                        data = self._read_json()
                        plan = str(data.get("plan", ""))
                        if plan not in ("basic", "pro"):
                            self._error("Plan no válido")
                            return
                        conn.execute(
                            "UPDATE conductors SET plan = ? WHERE id = ?", (plan, cid)
                        )
                        if plan == "pro":
                            conn.execute(
                                """INSERT INTO subscriptions
                                   (conductor_id, weekly_price, paid_at)
                                   VALUES (?, 10.0, ?)""",
                                (cid, now()),
                            )
                    conn.commit()
                    updated = conn.execute(
                        "SELECT * FROM conductors WHERE id = ?", (cid,)
                    ).fetchone()
                    self._json({"conductor": public_driver(updated, True)})
                    return

                self._error("Endpoint no encontrado", 404)
        except ValueError as exc:
            self._error(str(exc))
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self._error("Error interno del servidor", 500)


def main() -> None:
    init_db()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True
    print("=" * 58)
    print("  MotoYa Web - app para pedir mototaxi en Trinidad")
    print(f"  Abrir: http://localhost:{PORT}")
    print("  Usuarios demo: pasajero1 / juan / rosa / luis / ana /")
    print("                 carlos / admin   (clave: demo123)")
    print("  Ctrl+C para detener")
    print("=" * 58)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
