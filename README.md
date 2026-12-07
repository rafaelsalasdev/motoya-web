# 🛵 MotoYa — Pedidos de mototaxi con tarifa fija

Aplicación web funcional para pedir un mototaxi en **Trinidad (Beni)** con precio claro, conductor verificado y seguimiento del viaje. Implementa el flujo crítico del prototipo **MotoYa: Puente Tecnología–Negocio** con roles de pasajero, conductor y administración.

> Stack 100 % open source y sin dependencias externas: **Python + SQLite + HTML/CSS/JS**.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/DB-SQLite-003B57?logo=sqlite&logoColor=white)
![API REST](https://img.shields.io/badge/API-REST-2E8B57)
![Sin dependencias](https://img.shields.io/badge/Dependencias-0-success)

![Pantalla de login](docs/screenshots/login.png)

## ✨ Funcionalidades

- **Pasajero**: elige origen y destino, ve la tarifa fija antes de confirmar, pide el mototaxi y califica el viaje.
- **Conductor**: recibe pedidos asignados, acepta, completa el viaje y muestra su perfil, placa y calificación.
- **Administración**: métricas del negocio, verificación de conductores y activación del plan Pro.
- **Asignación inteligente**: prioriza conductor **Pro → verificado → mejor calificación**.
- **Tarifa por zona**: 20 zonas reales de Trinidad con distancias por carretera (OSRM/OpenStreetMap).
- **Confirmación por WhatsApp**: enlace `wa.me` con mensaje prellenado.
- **Modelo freemium**: conductores Pro con prioridad y suscripción semanal.
- **Salud del servicio**: endpoint `/api/health` para monitoreo.

## 🖼️ Capturas

| Login | Panel del pasajero | Panel de administración |
|---|---|---|
| ![Login](docs/screenshots/login.png) | ![Pasajero](docs/screenshots/pasajero.png) | ![Admin](docs/screenshots/admin.png) |

## 🚀 Inicio rápido

Requiere **Python 3.10+** (probado con 3.12). No hay que instalar paquetes.

```powershell
python app.py
```

Abrir en el navegador: **http://localhost:8010**

La base de datos `data/motoya.db` se crea automáticamente con 5 conductores, 20 zonas, tarifas y viajes de ejemplo.

### Usuarios de demostración

Clave para todos: **`demo123`**

| Usuario | Rol | Para probar |
|---|---|---|
| `pasajero1` | Pasajero | Pedir moto, confirmar, calificar |
| `juan`, `rosa`, `luis`, `ana`, `carlos` | Conductor | Ver pedidos asignados, aceptar y completar |
| `admin` | Administración | Métricas, verificar conductores, activar plan Pro |

La pantalla de login incluye accesos rápidos por rol.

## 🧭 Flujo crítico

1. Abrir la app e ingresar como pasajero.
2. Elegir **origen** y **destino** (2 toques).
3. Ver la **tarifa fija** calculada por distancia real.
4. Tocar **Pedir moto** (3.er toque).
5. Ver el conductor asignado: foto, placa, calificación, verificado y plan.
6. Confirmar por **WhatsApp**.
7. Marcar **Ya llegué / Completado**.
8. **Calificar** de 1 a 5 estrellas; el promedio se recalcula solo.

## 🧱 Arquitectura

```text
MotoYa_Web/
├── app.py                  # Servidor HTTP, API REST, sesiones y reglas de negocio
├── database.py             # Esquema SQLite, tarifas y datos semilla
├── zone_distances.json     # Matriz de distancias entre zonas
├── static/
│   ├── index.html          # Estructura de la SPA
│   ├── styles.css          # Diseño responsive (amarillo/negro)
│   ├── app.js              # Renderizado por rol y consumo de la API
│   └── avatars/            # Fotos SVG de los conductores
├── data/                   # Base de datos generada al iniciar
└── docs/screenshots/       # Capturas para el README
```

### API REST

| Método | Endpoint | Uso |
|---|---|---|
| `GET` | `/api/health` | Disponibilidad del servicio |
| `GET` | `/api/bootstrap` | Usuario actual, zonas, tarifas y conductores |
| `POST` | `/api/login` / `/api/logout` | Sesiones |
| `GET` | `/api/zones` | Zonas y matriz de tarifas |
| `POST` | `/api/rides` | Crear pedido y asignar conductor |
| `GET` | `/api/rides` | Viajes según el rol |
| `POST` | `/api/rides/{id}/confirm` | Confirmar / aceptar |
| `POST` | `/api/rides/{id}/complete` | Marcar completado |
| `POST` | `/api/rides/{id}/rate` | Guardar calificación |
| `GET` | `/api/conductors` | Lista de conductores |
| `POST` | `/api/conductors/{id}/verify` | Verificar conductor |
| `POST` | `/api/conductors/{id}/plan` | Cambiar plan (`basic` / `pro`) |
| `GET` | `/api/admin/metrics` | Métricas de negocio y técnicas |

## 💰 Tarifas por distancia

| Distancia | Tarifa |
|---|---|
| Hasta 3 km | Bs 7 |
| 3–7 km | Bs 11 |
| 7–15 km | Bs 15 |
| Más de 15 km | Bs 19 (tope Bs 20) |

Las distancias se obtuvieron de OpenStreetMap con OSRM. La matriz completa vive en `zone_distances.json` y en la tabla `fares`.

## 🎯 Lo que demuestra este proyecto

- API REST completa usando solo la biblioteca estándar de Python.
- Modelado de datos y reglas de negocio en SQLite.
- Autenticación por sesiones y autorización por roles.
- SPA en JavaScript puro con renderizado por rol.
- Diseño responsive y flujo de usuario de 3 toques.
- Métricas de negocio y modelo de suscripción.

## ⚠️ Nota de seguridad

Es un **prototipo funcional**. Las sesiones viven en memoria y las claves de demostración están en texto plano. Para producción se recomienda:

- Hash de contraseñas con bcrypt/Argon2 y *salt*.
- Sesiones persistentes con expiración.
- HTTPS y variables de entorno para secretos.
- Validación y rate limiting en la API.

## 👤 Autor

**Jhon Rafael Salas Ara**
Estudiante de Ingeniería de Sistemas — Instituto Tecnológico INCOS, Trinidad (Beni), Bolivia.

Proyecto de la unidad 7.4 — 2026.
