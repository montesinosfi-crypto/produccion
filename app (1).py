#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sistema de Producción - Completo + editable
"""

from flask import Flask, request, redirect, url_for, session, render_template_string
from functools import wraps
from datetime import datetime, timedelta
import os, hashlib, json

# --- Zona horaria Ciudad de Mexico ---
try:
    from zoneinfo import ZoneInfo
    TZ_MX = ZoneInfo("America/Mexico_City")
except Exception:
    TZ_MX = None

def now_mx():
    if TZ_MX is not None:
        return datetime.now(TZ_MX).replace(tzinfo=None)
    return datetime.utcnow() - timedelta(hours=6)

def today_mx():
    return now_mx().strftime("%Y-%m-%d")

def now_str_mx():
    return now_mx().strftime("%Y-%m-%d %H:%M")

def fecha_entrega_auto_programa(fecha_salida):
    """Para tipo Programa: fecha_salida_maquila + 45 dias."""
    if not fecha_salida:
        return None
    try:
        d = datetime.strptime(str(fecha_salida)[:10], "%Y-%m-%d").date()
        return (d + timedelta(days=45)).strftime("%Y-%m-%d")
    except Exception:
        return None



app = Flask(__name__)
_INIT_DONE = False
APP_VERSION = "2026-12-10-v39-excel-programa"
app.secret_key = os.environ.get("SECRET_KEY", "clave_secreta_produccion_2026")

DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
USE_POSTGRES = bool(DATABASE_URL)

if USE_POSTGRES:
    import psycopg2, psycopg2.extras
else:
    import sqlite3
    from pathlib import Path
    DB_PATH = Path(__file__).parent / "produccion.db"


def get_db():
    if USE_POSTGRES:
        conn = psycopg2.connect(
            DATABASE_URL,
            connect_timeout=8,
            keepalives=1,
            keepalives_idle=30,
            keepalives_interval=10,
            keepalives_count=3,
        )
        try:
            with conn.cursor() as c:
                c.execute("SET TIME ZONE 'America/Mexico_City'")
            conn.commit()
        except Exception:
            pass
        return conn
    conn = sqlite3.connect(DB_PATH, timeout=8)
    conn.row_factory = sqlite3.Row
    return conn


def dcur(conn):
    if USE_POSTGRES:
        return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    return conn.cursor()


def ph():
    return "%s" if USE_POSTGRES else "?"


def init_db():
    conn = get_db()
    cur = conn.cursor()
    if USE_POSTGRES:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id SERIAL PRIMARY KEY, usuario TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL, nombre TEXT, area TEXT, activo INT DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS programas (
                id SERIAL PRIMARY KEY, numero_programa TEXT UNIQUE NOT NULL,
                estado TEXT DEFAULT 'En proceso',
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                creado_por TEXT, observaciones TEXT
            );
            CREATE TABLE IF NOT EXISTS puntos (
                id SERIAL PRIMARY KEY,
                programa_id INT REFERENCES programas(id) ON DELETE CASCADE,
                punto TEXT, modelo TEXT, color TEXT,
                tallas_json TEXT DEFAULT '{}',
                orden_id INT, estado TEXT DEFAULT 'Pendiente Trazo',
                trazo_confirmado INT DEFAULT 0,
                trazo_usuario TEXT, trazo_fecha TEXT, trazo_obs TEXT
            );
            CREATE TABLE IF NOT EXISTS ordenes (
                id SERIAL PRIMARY KEY, numero_orden TEXT UNIQUE NOT NULL,
                punto_id INT, programa_id INT, tipo TEXT DEFAULT 'Programa',
                modelo TEXT, color TEXT, tallas_json TEXT DEFAULT '{}',
                piezas_programadas INT DEFAULT 0, piezas_cortadas INT DEFAULT 0,
                fecha_inicio_corte TEXT, fecha_final_corte TEXT,
                fecha_tampografia TEXT, tampografia_lista TEXT DEFAULT 'No',
                estado_actual TEXT DEFAULT 'Corte',
                habilitado_estado TEXT, habilitado_usuario TEXT, habilitado_obs TEXT,
                maquilero TEXT, fecha_salida_maquila TEXT, fecha_entrega_maquila TEXT,
                maquila_usuario TEXT, maquila_obs TEXT,
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP, creado_por TEXT
            );
            CREATE TABLE IF NOT EXISTS notificaciones (
                id SERIAL PRIMARY KEY,
                orden_id INT,
                numero_orden TEXT,
                mensaje TEXT,
                usuario TEXT,
                leida INT DEFAULT 0,
                fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS tendidos (
                id SERIAL PRIMARY KEY,
                orden_id INT,
                persona1 TEXT,
                persona2 TEXT,
                fecha_inicio TEXT,
                hora_inicio TEXT,
                fecha_fin TEXT,
                hora_fin TEXT,
                bloques_base INT DEFAULT 0,
                bloques_entretela INT DEFAULT 0,
                bloques_combinacion INT DEFAULT 0,
                observaciones TEXT,
                registrado_por TEXT,
                fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

        """)
        for sql in [
            "ALTER TABLE puntos ADD COLUMN IF NOT EXISTS trazo_confirmado INT DEFAULT 0",
            "ALTER TABLE puntos ADD COLUMN IF NOT EXISTS trazo_usuario TEXT",
            "ALTER TABLE puntos ADD COLUMN IF NOT EXISTS trazo_fecha TEXT",
            "ALTER TABLE puntos ADD COLUMN IF NOT EXISTS trazo_obs TEXT",
            "ALTER TABLE puntos ADD COLUMN IF NOT EXISTS orden_id INT",
            "ALTER TABLE puntos ADD COLUMN IF NOT EXISTS estado TEXT DEFAULT 'Pendiente Trazo'",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS punto_id INT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS programa_id INT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS tipo TEXT DEFAULT 'Programa'",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS modelo TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS color TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS tallas_json TEXT DEFAULT '{}'",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS piezas_programadas INT DEFAULT 0",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS piezas_cortadas INT DEFAULT 0",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS fecha_inicio_corte TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS fecha_final_corte TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS fecha_tampografia TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS tampografia_lista TEXT DEFAULT 'No'",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS habilitado_estado TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS habilitado_usuario TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS habilitado_obs TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS maquilero TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS fecha_salida_maquila TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS fecha_entrega_maquila TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS fecha_entrega_programada TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS reagendados INT DEFAULT 0",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS historial_reagenda TEXT DEFAULT '[]'",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS maquila_usuario TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS maquila_obs TEXT",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS ubicacion TEXT DEFAULT 'Taller'",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS piezas_enviadas INT DEFAULT 0",
            "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS piezas_entregadas INT DEFAULT 0",
        ]:
            try: cur.execute(sql)
            except: pass
    else:
        cur.executescript("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT, usuario TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL, nombre TEXT, area TEXT, activo INTEGER DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS programas (
                id INTEGER PRIMARY KEY AUTOINCREMENT, numero_programa TEXT UNIQUE NOT NULL,
                estado TEXT DEFAULT 'En proceso', fecha_creacion TEXT DEFAULT CURRENT_TIMESTAMP,
                creado_por TEXT, observaciones TEXT
            );
            CREATE TABLE IF NOT EXISTS puntos (
                id INTEGER PRIMARY KEY AUTOINCREMENT, programa_id INTEGER,
                punto TEXT, modelo TEXT, color TEXT, tallas_json TEXT DEFAULT '{}',
                orden_id INTEGER, estado TEXT DEFAULT 'Pendiente Trazo',
                trazo_confirmado INTEGER DEFAULT 0, trazo_usuario TEXT, trazo_fecha TEXT, trazo_obs TEXT
            );
            CREATE TABLE IF NOT EXISTS ordenes (
                id INTEGER PRIMARY KEY AUTOINCREMENT, numero_orden TEXT UNIQUE NOT NULL,
                punto_id INTEGER, programa_id INTEGER, tipo TEXT DEFAULT 'Programa',
                modelo TEXT, color TEXT, tallas_json TEXT DEFAULT '{}',
                piezas_programadas INTEGER DEFAULT 0, piezas_cortadas INTEGER DEFAULT 0,
                fecha_inicio_corte TEXT, fecha_final_corte TEXT,
                fecha_tampografia TEXT, tampografia_lista TEXT DEFAULT 'No',
                estado_actual TEXT DEFAULT 'Corte',
                habilitado_estado TEXT, habilitado_usuario TEXT, habilitado_obs TEXT,
                maquilero TEXT, fecha_salida_maquila TEXT, fecha_entrega_maquila TEXT,
                maquila_usuario TEXT, maquila_obs TEXT,
                fecha_creacion TEXT DEFAULT CURRENT_TIMESTAMP, creado_por TEXT
            );
            CREATE TABLE IF NOT EXISTS notificaciones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                orden_id INTEGER,
                numero_orden TEXT,
                mensaje TEXT,
                usuario TEXT,
                leida INTEGER DEFAULT 0,
                fecha TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS tendidos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                orden_id INTEGER,
                persona1 TEXT,
                persona2 TEXT,
                fecha_inicio TEXT,
                hora_inicio TEXT,
                fecha_fin TEXT,
                hora_fin TEXT,
                bloques_base INTEGER DEFAULT 0,
                bloques_entretela INTEGER DEFAULT 0,
                bloques_combinacion INTEGER DEFAULT 0,
                observaciones TEXT,
                registrado_por TEXT,
                fecha_registro TEXT DEFAULT CURRENT_TIMESTAMP
            );

        """)
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM usuarios")
    row = cur.fetchone()
    c = row[0] if not isinstance(row, dict) else list(row.values())[0]
    if c == 0:
        def h(p): return hashlib.sha256(p.encode()).hexdigest()
        for u in [
            ("admin", h("admin123"), "Administrador", "Admin"),
            ("programa", h("programa123"), "Programa", "Programa"),
            ("trazo", h("trazo123"), "Trazo", "Trazo"),
            ("corte", h("corte123"), "Corte", "Corte"),
            ("gerente", h("gerente123"), "Gerente", "Gerente"),
            ("habilitado", h("habilitado123"), "Habilitado", "Habilitado"),
            ("DISEÑO", h("DISEÑO123"), "Diseño", "Diseño"),
            ("ADUANA", h("ADUANA123"), "Aduana", "Aduana"),
        ]:
            if USE_POSTGRES:
                cur.execute("INSERT INTO usuarios (usuario,password_hash,nombre,area) VALUES (%s,%s,%s,%s)", u)
            else:
                cur.execute("INSERT INTO usuarios (usuario,password_hash,nombre,area) VALUES (?,?,?,?)", u)
        conn.commit()

    # Asegurar usuario DISEÑO (solo consulta)
    try:
        if USE_POSTGRES:
            cur.execute("SELECT id FROM usuarios WHERE usuario=%s", ("DISEÑO",))
            if not cur.fetchone():
                cur.execute("INSERT INTO usuarios (usuario,password_hash,nombre,area) VALUES (%s,%s,%s,%s)",
                            ("DISEÑO", hashlib.sha256("DISEÑO123".encode()).hexdigest(), "Diseño", "Diseño"))
                conn.commit()
        else:
            cur.execute("SELECT id FROM usuarios WHERE usuario=?", ("DISEÑO",))
            if not cur.fetchone():
                cur.execute("INSERT INTO usuarios (usuario,password_hash,nombre,area) VALUES (?,?,?,?)",
                            ("DISEÑO", hashlib.sha256("DISEÑO123".encode()).hexdigest(), "Diseño", "Diseño"))
                conn.commit()
    except Exception as e:
        print("diseno user:", e)

    # Asegurar usuarios y contraseñas estandar (conn sigue abierta)
    try:
        usuarios_std = [
            ("admin", "admin123", "Administrador", "Admin"),
            ("programa", "programa123", "Programa", "Programa"),
            ("trazo", "trazo123", "Trazo", "Trazo"),
            ("corte", "corte123", "Corte", "Corte"),
            ("gerente", "gerente123", "Gerente", "Gerente"),
            ("habilitado", "habilitado123", "Habilitado", "Habilitado"),
            ("DISEÑO", "DISEÑO123", "Diseño", "Diseño"),
            ("ADUANA", "ADUANA123", "Aduana", "Aduana"),
        ]
        for u, pw, nom, area in usuarios_std:
            hpw = hashlib.sha256(pw.encode()).hexdigest()
            if USE_POSTGRES:
                cur.execute("SELECT id FROM usuarios WHERE usuario=%s", (u,))
                row = cur.fetchone()
                if row:
                    cur.execute("UPDATE usuarios SET password_hash=%s, nombre=%s, area=%s, activo=1 WHERE usuario=%s",
                                (hpw, nom, area, u))
                else:
                    cur.execute("INSERT INTO usuarios (usuario,password_hash,nombre,area,activo) VALUES (%s,%s,%s,%s,1)",
                                (u, hpw, nom, area))
            else:
                cur.execute("SELECT id FROM usuarios WHERE usuario=?", (u,))
                row = cur.fetchone()
                if row:
                    cur.execute("UPDATE usuarios SET password_hash=?, nombre=?, area=?, activo=1 WHERE usuario=?",
                                (hpw, nom, area, u))
                else:
                    cur.execute("INSERT INTO usuarios (usuario,password_hash,nombre,area,activo) VALUES (?,?,?,?,1)",
                                (u, hpw, nom, area))
        conn.commit()
        print("usuarios OK: admin, programa, trazo, corte, gerente, habilitado, DISEÑO, ADUANA")
    except Exception as e:
        print("ensure users:", e)

    try:
        if USE_POSTGRES:
            cur.execute("ALTER TABLE tendidos ADD COLUMN IF NOT EXISTS bloques_json TEXT DEFAULT '[]'")
        else:
            try:
                cur.execute("ALTER TABLE tendidos ADD COLUMN bloques_json TEXT DEFAULT '[]'")
            except Exception:
                pass
        conn.commit()
    except Exception as e:
        print("bloques_json col:", e)


    try:
        if USE_POSTGRES:
            for sql in [
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS muestra_maestra TEXT DEFAULT 'No'",
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS aduana_entrega_ok TEXT DEFAULT 'No'",
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS aduana_fecha_entrega TEXT",
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS aduana_pasos_ok TEXT DEFAULT 'No'",
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS aduana_usuario TEXT",
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS aduana_obs TEXT",
            ]:
                try: cur.execute(sql)
                except Exception: pass
        else:
            for col in ["muestra_maestra","aduana_entrega_ok","aduana_fecha_entrega","aduana_pasos_ok","aduana_usuario","aduana_obs"]:
                try: cur.execute("ALTER TABLE ordenes ADD COLUMN "+col+" TEXT")
                except Exception: pass
        conn.commit()
        print("aduana cols ok")
    except Exception as e:
        print("aduana cols:", e)

    print("✓ DB lista")
    try:
        conn.close()
    except Exception:
        pass



def hp(p): return hashlib.sha256(p.encode()).hexdigest()




def badge_estado(est):
    m = {"En_Tendido":("badge-pend","En tendido"),"En_Corte":("badge-pend","En corte"),"Listo_Taller":("badge-info","Listo en taller"),
         "Enviado_Maquila":("badge-warn","Enviado a maquila"),"Entregado_Parcial":("badge-warn","Entrega parcial"),
         "Terminado":("badge-ok","Terminado"),"Corte":("badge-pend","En corte"),
         "En_Maquila":("badge-warn","En maquila"),"Habilitado":("badge-info","Habilitado")}
    cls, label = m.get(est or "", ("badge-info", est or "-"))
    return '<span class="badge %s">%s</span>' % (cls, label)

def badge_ubicacion(ubi):
    if (ubi or "Taller") == "Maquila":
        return '<span class="badge badge-warn">En maquila</span>'
    return '<span class="badge badge-info">En taller de corte</span>'

def fmt_kg(val):
    try:
        v = float(val or 0)
        if not v:
            return "—"
        s = ("%.2f" % v).rstrip("0").rstrip(".")
        return s + " kg"
    except Exception:
        return "—"

def badge_tipo(tipo):
    """Etiqueta Especial vs Programa."""
    t = (tipo or "Programa").strip().lower()
    if "especial" in t:
        return '<span class="badge" style="background:#fce7f3;color:#9d174d;border:1px solid #f9a8d4">Especial</span>'
    return '<span class="badge" style="background:#e0e7ff;color:#3730a3;border:1px solid #a5b4fc">Programa</span>'


def ensure_tela_reposicion_cols(cur):
    """Kg tela de reposicion: salida, regreso y fecha de regreso."""
    for col in ("tela_reposicion_kg_salida", "tela_reposicion_kg_regreso", "tela_reposicion_fecha_regreso"):
        try:
            if USE_POSTGRES:
                cur.execute("ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS %s REAL DEFAULT 0" % col)
            else:
                try:
                    cur.execute("ALTER TABLE ordenes ADD COLUMN %s REAL DEFAULT 0" % col)
                except Exception:
                    pass
        except Exception:
            pass

def week_range_lun_vie(ref=None):
    d = ref or now_mx().date()
    lun = d - timedelta(days=d.weekday())
    return lun, lun + timedelta(days=4)

def month_range(ref=None):
    d = ref or now_mx().date()
    ini = d.replace(day=1)
    if d.month == 12:
        fin = d.replace(year=d.year+1, month=1, day=1) - timedelta(days=1)
    else:
        fin = d.replace(month=d.month+1, day=1) - timedelta(days=1)
    return ini, fin


def crear_notificacion(orden_id, numero_orden, mensaje, usuario=None):
    try:
        conn = get_db(); cur = conn.cursor()
        user = usuario or (session.get("nombre") if session else None) or "Sistema"
        ahora = now_str_mx()
        if USE_POSTGRES:
            cur.execute("INSERT INTO notificaciones (orden_id,numero_orden,mensaje,usuario,fecha) VALUES (%s,%s,%s,%s,%s)",
                        (orden_id, str(numero_orden or ""), mensaje, user, ahora))
        else:
            cur.execute("INSERT INTO notificaciones (orden_id,numero_orden,mensaje,usuario,fecha) VALUES (?,?,?,?,?)",
                        (orden_id, str(numero_orden or ""), mensaje, user, ahora))
        conn.commit(); conn.close()
    except Exception as e:
        print("notif error:", e)

def count_notificaciones():
    try:
        conn = get_db(); cur = dcur(conn)
        cur.execute("SELECT COUNT(*) as c FROM notificaciones WHERE leida=0")
        row = cur.fetchone()
        conn.close()
        if not row:
            return 0
        return int(row["c"] if isinstance(row, dict) else row[0] or 0)
    except Exception:
        return 0

def list_notificaciones(limit=8):
    try:
        conn = get_db(); cur = dcur(conn)
        if USE_POSTGRES:
            cur.execute("SELECT id, orden_id, numero_orden, mensaje, usuario, fecha, leida FROM notificaciones ORDER BY id DESC LIMIT %s", (int(limit),))
        else:
            cur.execute("SELECT id, orden_id, numero_orden, mensaje, usuario, fecha, leida FROM notificaciones ORDER BY id DESC LIMIT ?", (int(limit),))
        rows = cur.fetchall() or []
        conn.close()
        return rows
    except Exception:
        return []

def parse_num(val):
    """Extrae numero de strings como '2.5 m' o '12'."""
    if val is None:
        return 0.0
    s = str(val).strip().replace(",", ".")
    num = ""
    for ch in s:
        if ch.isdigit() or ch == ".":
            num += ch
        elif num:
            break
    try:
        return float(num) if num else 0.0
    except Exception:
        return 0.0

def metros_bloque(b):
    """Metros de tela = largo x cantidad de lienzos."""
    return parse_num(b.get("largo")) * parse_num(b.get("lienzos"))

def bloques_from_tendido(t):
    try:
        return json.loads(t.get("bloques_json") or "[]")
    except Exception:
        return []

def total_metros_tendido(t):
    return sum(metros_bloque(b) for b in bloques_from_tendido(t))


def horas_laborables_dia(fecha_str):
    """Horas netas del dia segun horario: Lun 8-18 (-1h) = 9; Mar-Vie 8-17:30 (-1h) = 8.5; Sab/Dom 0."""
    try:
        d = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
    except Exception:
        return 0.0
    wd = d.weekday()  # 0=lun
    if wd == 0:
        return 9.0
    if 1 <= wd <= 4:
        return 8.5
    return 0.0

def horas_laborables_rango(fi, ff):
    total = 0.0
    try:
        a = datetime.strptime(fi[:10], "%Y-%m-%d").date()
        b = datetime.strptime(ff[:10], "%Y-%m-%d").date()
    except Exception:
        return 0.0
    cur = a
    while cur <= b:
        total += horas_laborables_dia(cur.strftime("%Y-%m-%d"))
        cur = cur + timedelta(days=1)
    return total


def _ventanas_laborables(d):
    """Lista de (inicio, fin) datetime del dia laborable (sin comida 14-15).
    Lun: 8-14 y 15-18. Mar-Vie: 8-14 y 15-17:30. Sab/Dom: vacio.
    """
    wd = d.weekday()
    if wd == 0:  # lunes
        return [
            (datetime(d.year, d.month, d.day, 8, 0), datetime(d.year, d.month, d.day, 14, 0)),
            (datetime(d.year, d.month, d.day, 15, 0), datetime(d.year, d.month, d.day, 18, 0)),
        ]
    if 1 <= wd <= 4:  # mar-vie
        return [
            (datetime(d.year, d.month, d.day, 8, 0), datetime(d.year, d.month, d.day, 14, 0)),
            (datetime(d.year, d.month, d.day, 15, 0), datetime(d.year, d.month, d.day, 17, 30)),
        ]
    return []

def _parse_hm(h):
    """Normaliza hora a HH:MM."""
    if not h:
        return None
    s = str(h).strip()
    parts = s.replace(".", ":").split(":")
    try:
        hh = int(parts[0])
        mm = int(parts[1]) if len(parts) > 1 else 0
        return "%02d:%02d" % (hh, mm)
    except Exception:
        return None

def minutos_tendido(fi, hi, ff, hf):
    """Minutos REALES en jornada (sin noche ni comida 14-15).
    Cruce de dias: corta a fin de jornada y reanuda 8:00.
    """
    try:
        if not fi or not ff:
            return None
        hi_n = _parse_hm(hi) or "08:00"
        hf_n = _parse_hm(hf)
        if not hf_n:
            return None  # sin hora fin = incompleto, no contar
        a = datetime.strptime(str(fi)[:10] + " " + hi_n, "%Y-%m-%d %H:%M")
        b = datetime.strptime(str(ff)[:10] + " " + hf_n, "%Y-%m-%d %H:%M")
        if b <= a:
            return None
        total = 0.0
        day = a.date()
        end_day = b.date()
        while day <= end_day:
            for w0, w1 in _ventanas_laborables(day):
                start = max(a, w0)
                finish = min(b, w1)
                if finish > start:
                    total += (finish - start).total_seconds() / 60.0
            day = day + timedelta(days=1)
        mins = int(round(total))
        # tope de seguridad: no mas de horas laborables del rango calendario
        max_h = horas_laborables_rango(str(fi)[:10], str(ff)[:10])
        if max_h > 0 and mins > max_h * 60 + 1:
            mins = int(round(max_h * 60))
        return mins if mins >= 0 else None
    except Exception as e:
        print("minutos_tendido:", e)
        return None


def minutos_tendido_calendario(fi, hi, ff, hf):
    """Minutos corridos (reloj) — solo referencia."""
    try:
        if not fi or not ff:
            return None
        hi = (hi or "00:00")[:5]
        hf = (hf or "00:00")[:5]
        a = datetime.strptime(str(fi)[:10] + " " + hi, "%Y-%m-%d %H:%M")
        b = datetime.strptime(str(ff)[:10] + " " + hf, "%Y-%m-%d %H:%M")
        mins = int((b - a).total_seconds() / 60)
        return mins if mins >= 0 else None
    except Exception:
        return None





IVA_MAQUILA = 0.16

def ensure_precios_table(cur, conn):
    """precios_maquila: precio por modelo + color (sin IVA)."""
    try:
        if USE_POSTGRES:
            cur.execute("""CREATE TABLE IF NOT EXISTS precios_maquila (
                id SERIAL PRIMARY KEY,
                modelo TEXT NOT NULL,
                color TEXT DEFAULT '',
                precio_sin_iva REAL NOT NULL DEFAULT 0,
                actualizado TEXT,
                actualizado_por TEXT
            )""")
            try:
                cur.execute("ALTER TABLE precios_maquila ADD COLUMN IF NOT EXISTS color TEXT DEFAULT ''")
            except Exception:
                pass
            try:
                cur.execute("ALTER TABLE precios_maquila DROP CONSTRAINT IF EXISTS precios_maquila_modelo_key")
            except Exception:
                pass
            try:
                cur.execute("""CREATE UNIQUE INDEX IF NOT EXISTS precios_maquila_modelo_color_uidx
                    ON precios_maquila (lower(modelo), lower(COALESCE(color, '')))""")
            except Exception as e:
                print("idx precios", e)
            cur.execute("ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS bultos INT DEFAULT 0")
            try:
                cur.execute("ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS tela_reposicion_kg_salida REAL DEFAULT 0")
                cur.execute("ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS tela_reposicion_kg_regreso REAL DEFAULT 0")
                cur.execute("ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS tela_reposicion_fecha_regreso TEXT")
            except Exception:
                pass
        else:
            cur.execute("""CREATE TABLE IF NOT EXISTS precios_maquila (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                modelo TEXT NOT NULL,
                color TEXT DEFAULT '',
                precio_sin_iva REAL NOT NULL DEFAULT 0,
                actualizado TEXT,
                actualizado_por TEXT
            )""")
            try:
                cur.execute("ALTER TABLE precios_maquila ADD COLUMN color TEXT DEFAULT ''")
            except Exception:
                pass
            try:
                cur.execute("ALTER TABLE ordenes ADD COLUMN bultos INTEGER DEFAULT 0")
            except Exception:
                pass
        if conn:
            conn.commit()
    except Exception as e:
        print("ensure precios", e)

def get_precio_modelo(modelo, color=None, cur=None):
    """Precio unitario sin IVA por modelo + color. Fallback a modelo sin color."""
    m = (modelo or "").strip()
    c = (color or "").strip()
    if not m:
        return 0.0
    cache = getattr(get_precio_modelo, "_cache", None)
    if cache is None:
        get_precio_modelo._cache = {}
        cache = get_precio_modelo._cache
    key = m.lower() + "|" + c.lower()
    if key in cache:
        return cache[key]
    close = False
    conn = None
    try:
        if cur is None:
            conn = get_db()
            cur = dcur(conn)
            close = True
            ensure_precios_table(cur, conn)
        val = 0.0
        row = None
        if USE_POSTGRES:
            cur.execute(
                "SELECT precio_sin_iva FROM precios_maquila WHERE lower(modelo)=lower(%s) AND lower(COALESCE(color,''))=lower(%s) LIMIT 1",
                (m, c)
            )
            row = cur.fetchone()
            if not row and c:
                cur.execute(
                    "SELECT precio_sin_iva FROM precios_maquila WHERE lower(modelo)=lower(%s) AND (color IS NULL OR color='') LIMIT 1",
                    (m,)
                )
                row = cur.fetchone()
        else:
            cur.execute(
                "SELECT precio_sin_iva FROM precios_maquila WHERE lower(modelo)=lower(?) AND lower(COALESCE(color,''))=lower(?) LIMIT 1",
                (m, c)
            )
            row = cur.fetchone()
            if not row and c:
                cur.execute(
                    "SELECT precio_sin_iva FROM precios_maquila WHERE lower(modelo)=lower(?) AND (color IS NULL OR color='') LIMIT 1",
                    (m,)
                )
                row = cur.fetchone()
        if row:
            if isinstance(row, dict):
                val = float(row.get("precio_sin_iva") or 0)
            else:
                val = float(row[0] or 0)
        cache[key] = val
        return val
    except Exception as e:
        print("get_precio", e)
        return 0.0
    finally:
        if close and conn is not None:
            try:
                conn.close()
            except Exception:
                pass

def calc_importe_maquila(precio_unit, piezas):
    """Subtotal = precio x piezas; IVA 16%; total = subtotal + IVA."""
    try:
        p = float(precio_unit or 0)
        n = float(piezas or 0)
    except Exception:
        p, n = 0.0, 0.0
    sub = round(p * n, 2)
    iva = round(sub * IVA_MAQUILA, 2)
    tot = round(sub + iva, 2)
    return {"precio": p, "piezas": n, "subtotal": sub, "iva": iva, "total": tot, "iva_pct": 16}


def is_admin_or_gerente():
    area = (session.get("area") or "").lower()
    usuario = (session.get("usuario") or "").lower()
    return (
        area in ("admin", "administrador", "gerente")
        or usuario in ("admin", "gerente")
    )


def admin_gerente_required(f):
    @wraps(f)
    def d(*a, **k):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if not is_admin_or_gerente():
            return page("No autorizado",
                '<div class="alert alert-err">Solo <strong>Admin</strong> y <strong>Gerente</strong> pueden ver esta seccion '
                '(Precios, Estadisticas, Productividad e importes de pago a maquila).</div>'
                '<a href="/" class="btn btn-outline">Volver al inicio</a>', session)
        return f(*a, **k)
    return d


def orden_cerrada_por_aduana(o):
    """True si aduana confirmo entrega completa (orden bloqueada)."""
    if not o:
        return False
    try:
        if str(o.get("orden_cerrada") or "").lower() in ("1", "si", "sí", "yes", "true"):
            return True
        ent = str(o.get("aduana_entrega_ok") or "").lower()
        pasos = str(o.get("aduana_pasos_ok") or "").lower()
        if ent in ("si", "sí", "yes") and pasos in ("si", "sí", "yes"):
            return True
    except Exception:
        return False
    return False

def is_aduana():
    area = (session.get("area") or "").lower()
    usuario = (session.get("usuario") or "").lower()
    return "aduana" in area or usuario == "aduana"

def can_edit_checklist_aduana():
    if is_aduana():
        return True
    return can_edit()


def factor_tipo_orden(tipo):
    """Pedido especial x2, programa x1."""
    t = (tipo or "").strip().lower()
    if "especial" in t or t == "especial":
        return 2.0
    return 1.0

def factor_modelo(modelo):
    """Pijama x2, bata x1.5, pantalon/filipina x1, gorro/bolsa x0.5."""
    m = (modelo or "").strip().lower()
    if not m:
        return 1.0
    if "pijama" in m or "pyjama" in m:
        return 2.0
    if "bata" in m:
        return 1.5
    if "gorro" in m or "bolsa" in m:
        return 0.5
    if "pantalon" in m or "pantalón" in m or "filipina" in m:
        return 1.0
    return 1.0

def piezas_productividad(piezas, modelo, tipo):
    """Piezas equivalentes = piezas_cortadas x factor_modelo x factor_tipo."""
    try:
        p = float(piezas or 0)
    except Exception:
        p = 0.0
    return p * factor_modelo(modelo) * factor_tipo_orden(tipo)

def can_edit():
    """Diseño y Aduana: no edicion general (Aduana solo checklist de salida)."""
    area = (session.get("area") or "").lower()
    usuario = (session.get("usuario") or "").lower()
    if area in ("diseño", "diseno", "aduana") or usuario in ("diseño", "diseno", "aduana"):
        return False
    return True



def edit_required(f):
    @wraps(f)
    def d(*a, **k):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if not can_edit():
            return page("Solo lectura",
                '<div class="alert alert-err">Tu usuario solo puede consultar (o confirmar Checklist si eres Aduana).</div>'
                '<a href="/" class="btn btn-outline">Volver al inicio</a>', session)
        return f(*a, **k)
    return d


def login_required(f):
    @wraps(f)
    def d(*a, **k):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*a, **k)
    return d


CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Segoe UI',system-ui,sans-serif;background:#f1f5f9;color:#1e293b}
.nav{background:#0f2744;color:#fff;padding:.8rem 1.3rem;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.5rem}
.nav a{color:rgba(255,255,255,.9);text-decoration:none;margin-left:.85rem;font-size:.84rem}
.container{max-width:1050px;margin:1.3rem auto;padding:0 1rem}
.card{background:#fff;border-radius:12px;padding:1.2rem;margin-bottom:1.1rem;box-shadow:0 1px 6px rgba(0,0,0,.07);border:1px solid #e2e8f0}
h1{font-size:1.3rem;color:#0f2744;margin-bottom:.35rem}
h2{font-size:1.05rem;color:#0f2744;margin-bottom:.6rem}
.btn{display:inline-block;padding:.45rem .9rem;border-radius:8px;border:none;font-weight:600;cursor:pointer;text-decoration:none;font-size:.84rem}
.btn-primary{background:#3b82f6;color:#fff}.btn-success{background:#059669;color:#fff}
.btn-warning{background:#d97706;color:#fff}.btn-outline{background:#fff;border:1px solid #cbd5e1;color:#475569}
.btn-danger{background:#dc2626;color:#fff}.btn-sm{padding:.25rem .55rem;font-size:.75rem}
.alert{padding:.7rem 1rem;border-radius:8px;margin-bottom:.9rem}
.alert-ok{background:#d1fae5;color:#065f46}.alert-err{background:#fee2e2;color:#991b1b}
table{width:100%;border-collapse:collapse;font-size:.84rem}
th{background:#f8fafc;padding:.55rem;text-align:left;border-bottom:2px solid #e2e8f0;font-size:.72rem;text-transform:uppercase;color:#64748b}
td{padding:.5rem;border-bottom:1px solid #f1f5f9}
.badge{display:inline-block;padding:.15rem .5rem;border-radius:999px;font-size:.68rem;font-weight:600}
.badge-pend{background:#fef3c7;color:#92400e}.badge-ok{background:#d1fae5;color:#065f46}
.badge-info{background:#dbeafe;color:#1e40af}.badge-warn{background:#ffedd5;color:#9a3412}
label{display:block;font-weight:600;margin-bottom:.2rem;font-size:.82rem}
input,select,textarea{width:100%;padding:.48rem .7rem;border:1px solid #cbd5e1;border-radius:8px;margin-bottom:.75rem;font-size:.88rem}
.form-row{display:flex;gap:.8rem;flex-wrap:wrap}.form-row>div{flex:1;min-width:120px}
.tallas{display:flex;flex-wrap:wrap;gap:.3rem;margin-bottom:.55rem}
.tallas div{text-align:center}.tallas input{width:54px;margin:0}.tallas label{font-size:.68rem}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:1rem}
@media(max-width:700px){.grid2{grid-template-columns:1fr}}
.bell-wrap{position:relative;display:inline-block;margin-left:.9rem;vertical-align:middle}.bell-btn{background:transparent;border:none;color:#fff;font-size:1.2rem;cursor:pointer;padding:.15rem .35rem}.bell-badge{position:absolute;top:-5px;right:-8px;background:#ef4444;color:#fff;font-size:.65rem;font-weight:700;border-radius:999px;min-width:16px;height:16px;line-height:16px;text-align:center;padding:0 4px}.bell-drop{display:none;position:absolute;right:0;top:2.1rem;background:#fff;color:#1e293b;width:340px;max-height:380px;overflow:auto;border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.18);z-index:200;border:1px solid #e2e8f0;text-align:left}.bell-drop.open{display:block}.bell-item{padding:.65rem .85rem;border-bottom:1px solid #f1f5f9;font-size:.8rem}.bell-item.unread{background:#eff6ff}.bell-item a{color:#1e40af;text-decoration:none;font-weight:600}.bell-time{color:#94a3b8;font-size:.7rem;margin-top:.15rem}.bell-head{padding:.55rem .85rem;font-weight:600;font-size:.82rem;border-bottom:1px solid #e2e8f0;display:flex;justify-content:space-between}
"""

def page(title, body, user=None):
    nav = ""
    if user:
        ncount = count_notificaciones()
        badge = ('<span class="bell-badge">' + str(ncount) + '</span>') if ncount else ""
        items = list_notificaciones(6)
        drop_html = '<div class="bell-head"><span>Alertas</span><a href="/notificaciones/leer-todas" style="font-size:.75rem;color:#3b82f6">Marcar todas leidas</a></div>'
        if not items:
            drop_html += '<div class="bell-item" style="color:#94a3b8">Sin notificaciones</div>'
        else:
            for n in items:
                unread = " unread" if not n.get("leida") else ""
                oid = n.get("orden_id") or ""
                num = n.get("numero_orden") or ""
                msg = n.get("mensaje") or ""
                usr = n.get("usuario") or ""
                fecha = str(n.get("fecha") or "")[:16]
                link = ('<a href="/orden/' + str(oid) + '">Orden ' + str(num) + '</a>') if oid else ("Orden " + str(num))
                drop_html += (
                    '<div class="bell-item' + unread + '">' + link + "<br>" + msg
                    + '<div class="bell-time">' + usr + " · " + fecha + "</div></div>"
                )
        bell = (
            '<div class="bell-wrap">'
            '<button type="button" class="bell-btn" onclick="var d=document.getElementById(\'bellDrop\');d.classList.toggle(\'open\')" title="Notificaciones">🔔'
            + badge + "</button>"
            '<div class="bell-drop" id="bellDrop">' + drop_html + "</div></div>"
        )
        links_base = (
            '<a href="/">Inicio</a><a href="/programas">Programas</a>'
            '<a href="/ordenes">Ordenes</a><a href="/consultas">Consultas</a>'
        )
        links_edit_extra = '<a href="/orden/especial">+ Especial</a>' if can_edit() else ""
        links_agenda = '<a href="/agenda">Agenda</a><a href="/checklist">Checklist</a>'
        links_tela = ''
        if is_aduana() or is_admin_or_gerente():
            links_tela = '<a href="/regreso-telas">Regreso telas</a>'
        # Solo Admin y Gerente: precios, estadisticas, productividad
        links_ger = ""
        if is_admin_or_gerente():
            links_ger = (
                '<a href="/precios">Precios</a>'
                '<a href="/resumen-tela">Resumen tela</a>'
                '<a href="/estadisticas">Estadisticas</a>'
                '<a href="/analisis-tiempos">Tiempos / Lead Time</a><a href="/productividad">Productividad</a><a href="/importar-entregas">Importar entregas</a><a href="/recibidos">Recibidos</a>'
            )
        ro_tag = ' <span style="margin-left:.8rem;font-size:.8rem;opacity:.85">(Solo lectura)</span>' if not can_edit() else ""
        links = links_base + links_edit_extra + links_agenda + links_tela + links_ger + ro_tag
        nav = (
            '<div class="nav"><div><strong>Sistema de Produccion</strong> ' + links + "</div>"
            '<div style="display:flex;align-items:center;gap:.3rem">' + bell + " "
            + str(user.get("nombre", "")) + " (" + str(user.get("area", "")) + ') '
            + '<a href="/logout">Salir</a></div></div>'
        )
    return (
        '<!DOCTYPE html><html lang="es"><head><meta charset="UTF-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>" + str(title) + "</title><style>" + CSS + "</style></head><body>"
        + nav + '<div class="container"><div style="text-align:right;font-size:.65rem;color:#94a3b8;margin-bottom:.3rem">v ' + APP_VERSION + '</div>' + body + "</div>"
        "<script>document.addEventListener('click',function(e){var w=document.querySelector('.bell-wrap');"
        "var d=document.getElementById('bellDrop');if(!w||!d)return;if(!w.contains(e.target))d.classList.remove('open');});</script>"
        "</body></html>"
    )


@app.route("/login", methods=["GET","POST"])
def login():
    err = ""
    if request.method == "POST":
        u = request.form.get("usuario","").strip()
        p = request.form.get("password","")
        try:
            conn = get_db(); cur = dcur(conn)
            # buscar usuario sin importar mayusculas
            if USE_POSTGRES:
                cur.execute("SELECT * FROM usuarios WHERE LOWER(usuario)=LOWER(%s) AND activo=1", (u,))
            else:
                cur.execute("SELECT * FROM usuarios WHERE LOWER(usuario)=LOWER(?) AND activo=1", (u,))
            user = cur.fetchone(); conn.close()
            if user and user["password_hash"] == hp(p):
                session.update({"user_id":user["id"],"nombre":user["nombre"],"area":user["area"],"usuario":user["usuario"]})
                return redirect(url_for("index"))
            err = "Usuario o contraseña incorrectos"
        except Exception as e:
            err = str(e)
    body = f'''<div style="max-width:380px;margin:3rem auto" class="card">
        <h1 style="text-align:center">Sistema de Producción</h1>
        <p style="text-align:center;color:#64748b;margin-bottom:1rem">Inicia sesión</p>
        {"<div class='alert alert-err'>"+err+"</div>" if err else ""}
        <form method="POST"><label>Usuario</label><input name="usuario" required autofocus>
        <label>Contraseña</label><input type="password" name="password" required>
        <button class="btn btn-primary" style="width:100%;padding:.7rem">Entrar</button></form>
        </div>'''
    return page("Login", body)



@app.route("/notificaciones/leer-todas")
@login_required
def notificaciones_leer_todas():
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("UPDATE notificaciones SET leida=1 WHERE leida=0")
        conn.commit()
    except Exception as e:
        print(e)
    conn.close()
    return redirect(request.referrer or url_for("index"))

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    conn = get_db(); cur = dcur(conn)
    cur.execute("SELECT COUNT(*) as c FROM programas")
    row = cur.fetchone()
    nprog = row["c"] if isinstance(row, dict) else row[0]
    cur.execute("SELECT COUNT(*) as c FROM ordenes")
    row = cur.fetchone()
    nord = row["c"] if isinstance(row, dict) else row[0]
    cur.execute("SELECT id, numero_orden, modelo, color, tipo, estado_actual, ubicacion, piezas_cortadas FROM ordenes ORDER BY id DESC LIMIT 10")
    ordenes = cur.fetchall()
    conn.close()
    rows = ""
    for o in ordenes:
        rows += f'''<tr><td><strong>{o["numero_orden"]}</strong></td>
            <td>{o.get("modelo") or "—"} / {o.get("color") or ""}</td>
            <td>{o.get("piezas_programadas") or 0}</td>
            <td>{o.get("piezas_cortadas") or 0}</td>
            <td><span class="badge badge-info">{o["estado_actual"]}</span></td>
            <td><a href="/orden/{o["id"]}" class="btn btn-outline btn-sm">Ver</a></td></tr>'''
    body = f'''<div class="card"><h1>Panel de Producción</h1>
        <p style="color:#64748b">{nprog} programas · {nord} órdenes</p>
        <div style="margin-top:.8rem;display:flex;gap:.55rem;flex-wrap:wrap">
            <a href="/programa/nuevo" class="btn btn-primary">+ Programa</a>
            <a href="/orden/especial" class="btn btn-warning">+ Pedido Especial</a>
            <a href="/agenda" class="btn btn-outline">📅 Agenda</a>
        </div></div>
        <div class="card"><h2>Órdenes recientes</h2>
        {"<table><thead><tr><th>Orden</th><th>Modelo</th><th>Prog.</th><th>Cortadas</th><th>Estado</th><th></th></tr></thead><tbody>"+rows+"</tbody></table>" if rows else "<p style='color:#64748b'>Sin órdenes aún.</p>"}</div>'''
    return page("Inicio", body, session)


@app.route("/programas")
@login_required
def programas():
    conn = get_db(); cur = dcur(conn)
    cur.execute("SELECT * FROM programas ORDER BY id DESC")
    progs = cur.fetchall(); conn.close()
    rows = "".join(f'''<tr><td><strong>{p["numero_programa"]}</strong></td>
        <td><span class="badge badge-info">{p["estado"]}</span></td>
        <td>{p["creado_por"] or "—"}</td>
        <td>
            <a href="/programa/{p["id"]}" class="btn btn-outline btn-sm">Ver</a>
            <a href="/programa/editar/{p["id"]}" class="btn btn-outline btn-sm">Editar</a>
        </td></tr>''' for p in progs)
    body = f'''<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.55rem">
        <h1 style="margin:0">Programas de Corte</h1>
        <a href="/programa/nuevo" class="btn btn-primary">+ Nuevo</a></div></div>
        <div class="card">{"<table><thead><tr><th>Programa</th><th>Estado</th><th>Creado</th><th></th></tr></thead><tbody>"+rows+"</tbody></table>" if rows else "<p style='color:#64748b'>No hay programas.</p>"}</div>'''
    return page("Programas", body, session)


@app.route("/programa/nuevo", methods=["GET","POST"])
@login_required
@edit_required
def programa_nuevo():
    if request.method == "POST":
        num = request.form.get("numero_programa","").strip()
        obs = request.form.get("observaciones","").strip()
        puntos = request.form.getlist("punto[]")
        modelos = request.form.getlist("modelo[]")
        colores = request.form.getlist("color[]")
        tjs = request.form.getlist("tallas_json[]")
        user = session.get("nombre") or session.get("usuario")
        if not num: return redirect(url_for("programa_nuevo"))
        conn = get_db(); cur = conn.cursor()
        try:
            if USE_POSTGRES:
                cur.execute("INSERT INTO programas (numero_programa,creado_por,observaciones) VALUES (%s,%s,%s) RETURNING id", (num,user,obs))
                pid = cur.fetchone()[0]
            else:
                cur.execute("INSERT INTO programas (numero_programa,creado_por,observaciones) VALUES (?,?,?)", (num,user,obs))
                pid = cur.lastrowid
            for i in range(len(puntos)):
                if puntos[i].strip() and modelos[i].strip():
                    tj = tjs[i] if i < len(tjs) else "{}"
                    if USE_POSTGRES:
                        cur.execute("INSERT INTO puntos (programa_id,punto,modelo,color,tallas_json) VALUES (%s,%s,%s,%s,%s)",
                                    (pid, puntos[i].strip(), modelos[i].strip(), colores[i].strip(), tj))
                    else:
                        cur.execute("INSERT INTO puntos (programa_id,punto,modelo,color,tallas_json) VALUES (?,?,?,?,?)",
                                    (pid, puntos[i].strip(), modelos[i].strip(), colores[i].strip(), tj))
            conn.commit()
            return redirect(url_for("ver_programa", prog_id=pid))
        except Exception as e:
            conn.rollback()
            return page("Error", f'<div class="alert alert-err">{e}</div><a href="/programa/nuevo" class="btn btn-outline">Volver</a>', session)
        finally:
            conn.close()
    body = _form_programa(None, [], "")
    return page("Nuevo Programa", body, session)


@app.route("/programa/editar/<int:prog_id>", methods=["GET","POST"])
@login_required
@edit_required
def programa_editar(prog_id):
    conn = get_db(); cur = dcur(conn)
    cur.execute(f"SELECT * FROM programas WHERE id={ph()}", (prog_id,))
    prog = cur.fetchone()
    if not prog: conn.close(); return redirect(url_for("programas"))
    cur.execute(f"SELECT * FROM puntos WHERE programa_id={ph()} ORDER BY id", (prog_id,))
    puntos = cur.fetchall(); conn.close()

    if request.method == "POST":
        num = request.form.get("numero_programa","").strip()
        obs = request.form.get("observaciones","").strip()
        pts = request.form.getlist("punto[]")
        modelos = request.form.getlist("modelo[]")
        colores = request.form.getlist("color[]")
        tjs = request.form.getlist("tallas_json[]")
        ids_existentes = request.form.getlist("punto_id[]")
        conn = get_db(); cur = conn.cursor()
        try:
            if USE_POSTGRES:
                cur.execute("UPDATE programas SET numero_programa=%s, observaciones=%s WHERE id=%s", (num, obs, prog_id))
            else:
                cur.execute("UPDATE programas SET numero_programa=?, observaciones=? WHERE id=?", (num, obs, prog_id))
            # Actualizar / insertar puntos
            for i in range(len(pts)):
                if not pts[i].strip(): continue
                tj = tjs[i] if i < len(tjs) else "{}"
                pid_exist = ids_existentes[i] if i < len(ids_existentes) else ""
                if pid_exist and pid_exist.isdigit():
                    if USE_POSTGRES:
                        cur.execute("UPDATE puntos SET punto=%s,modelo=%s,color=%s,tallas_json=%s WHERE id=%s AND programa_id=%s",
                                    (pts[i].strip(), modelos[i].strip(), colores[i].strip(), tj, int(pid_exist), prog_id))
                    else:
                        cur.execute("UPDATE puntos SET punto=?,modelo=?,color=?,tallas_json=? WHERE id=? AND programa_id=?",
                                    (pts[i].strip(), modelos[i].strip(), colores[i].strip(), tj, int(pid_exist), prog_id))
                else:
                    if USE_POSTGRES:
                        cur.execute("INSERT INTO puntos (programa_id,punto,modelo,color,tallas_json) VALUES (%s,%s,%s,%s,%s)",
                                    (prog_id, pts[i].strip(), modelos[i].strip(), colores[i].strip(), tj))
                    else:
                        cur.execute("INSERT INTO puntos (programa_id,punto,modelo,color,tallas_json) VALUES (?,?,?,?,?)",
                                    (prog_id, pts[i].strip(), modelos[i].strip(), colores[i].strip(), tj))
            conn.commit()
            return redirect(url_for("ver_programa", prog_id=prog_id))
        except Exception as e:
            conn.rollback()
            return page("Error", f'<div class="alert alert-err">{e}</div>', session)
        finally:
            conn.close()

    body = _form_programa(prog, puntos, prog.get("observaciones") or "")
    return page("Editar Programa", body, session)


def _form_programa(prog, puntos, obs):
    num_val = prog["numero_programa"] if prog else ""
    titulo = f"Editar Programa: {num_val}" if prog else "Nuevo Programa de Corte"
    puntos_js = ""
    if puntos:
        for p in puntos:
            try: t = json.loads(p["tallas_json"] or "{}")
            except: t = {}
            puntos_js += f'addP("{p.get("id") or ""}","{p["punto"]}","{p["modelo"]}","{p["color"]}",{json.dumps(t)});'
    else:
        puntos_js = "addP('','','','',{});"
    return f'''<div class="card"><h1>{titulo}</h1>
    <form method="POST"><label>Número de Programa *</label>
    <input name="numero_programa" required value="{num_val}" placeholder="PROG-2026-001">
    <label>Observaciones</label><textarea name="observaciones" rows="2">{obs}</textarea>
    <h2 style="margin-top:1rem">Puntos</h2><div id="puntos"></div>
    <button type="button" class="btn btn-outline btn-sm" onclick="addP('','','','',{{}})" style="margin:.5rem 0 1rem">+ Punto</button>
    <div><button type="submit" class="btn btn-primary">Guardar</button>
    <a href="{"/programa/"+str(prog["id"]) if prog else "/programas"}" class="btn btn-outline">Cancelar</a></div></form></div>
    <script>
    const T=["XS","S","M","L","XL","XXL","3XL","4XL","5XL","6XL"]; let i=0;
    function addP(id,pto,mod,col,tallas){{
        const c=document.getElementById("puntos"); const d=document.createElement("div");
        d.className="card"; d.style="padding:.9rem;background:#f8fafc;margin-bottom:.5rem";
        d.innerHTML=`<input type="hidden" name="punto_id[]" value="${{id||''}}">
        <div class="form-row"><div><label>Punto</label><input name="punto[]" required value="${{pto||''}}"></div>
        <div><label>Modelo</label><input name="modelo[]" required value="${{mod||''}}"></div>
        <div><label>Color</label><input name="color[]" required value="${{col||''}}"></div></div>
        <label>Cantidades por talla</label><div class="tallas" id="t${{i}}"></div>
        <input type="hidden" name="tallas_json[]" id="j${{i}}" value='${{JSON.stringify(tallas||{{}})}}'>`;
        c.appendChild(d); const g=document.getElementById("t"+i);
        T.forEach(t=>{{const x=document.createElement("div");
        const v=(tallas&&tallas[t])?tallas[t]:0;
        x.innerHTML=`<label>${{t}}</label><input type="number" min="0" value="${{v}}" data-t="${{t}}" data-i="${{i}}" onchange="upd(${{i}})">`;
        g.appendChild(x)}}); i++;
    }}
    function upd(idx){{const o={{}}; document.querySelectorAll(`input[data-i="${{idx}}"]`).forEach(el=>{{if(+el.value>0)o[el.dataset.t]=+el.value}});
    document.getElementById("j"+idx).value=JSON.stringify(o)}}
    {puntos_js}
    </script>'''


@app.route("/programa/<int:prog_id>")
@login_required
def ver_programa(prog_id):
    conn = get_db(); cur = dcur(conn)
    cur.execute(f"SELECT * FROM programas WHERE id={ph()}", (prog_id,))
    prog = cur.fetchone()
    if not prog: conn.close(); return redirect(url_for("programas"))
    cur.execute(f"SELECT * FROM puntos WHERE programa_id={ph()} ORDER BY id", (prog_id,))
    puntos = cur.fetchall(); conn.close()
    rows = ""
    for p in puntos:
        try: tallas = json.loads(p["tallas_json"] or "{}")
        except: tallas = {}
        th = " ".join(f'<span class="badge badge-info">{k}:{v}</span>' for k,v in tallas.items()) or "—"
        prog_piezas = sum(int(v) for v in tallas.values() if str(v).isdigit())
        if p.get("trazo_confirmado"):
            trazo = f'<span class="badge badge-ok">✓ Trazo</span> <a href="/trazo/{p["id"]}" class="btn btn-outline btn-sm">Editar</a>'
        else:
            trazo = f'<a href="/trazo/{p["id"]}" class="btn btn-warning btn-sm">Confirmar Trazo</a>'
        if p.get("trazo_confirmado") and not p.get("orden_id"):
            orden = f'<a href="/corte/desde-punto/{p["id"]}" class="btn btn-primary btn-sm">Asignar Orden</a>'
        elif p.get("orden_id"):
            orden = f'<a href="/orden/{p["orden_id"]}" class="btn btn-outline btn-sm">Ver Orden</a>'
        else:
            orden = "—"
        puede_editar = can_edit()
        if p.get("orden_id"):
            borrar = '<span style="font-size:.72rem;color:#94a3b8">Tiene orden</span>'
        elif puede_editar:
            borrar = (
                '<form method="POST" action="/punto/eliminar/%s" style="display:inline" '
                'onsubmit="return confirm(\'¿Eliminar este punto? No se puede deshacer.\')">'
                '<button type="submit" class="btn btn-outline btn-sm" style="color:#dc2626;border-color:#fca5a5">Eliminar</button>'
                '</form>'
            ) % (p["id"],)
        else:
            borrar = "—"
        rows += f'''<tr><td><strong>{p["punto"]}</strong></td><td>{p["modelo"]}</td><td>{p["color"]}</td>
            <td>{th}<br><small>{prog_piezas} pzas</small></td><td>{trazo}</td><td>{orden}</td><td>{borrar}</td></tr>'''
    body = f'''<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.55rem">
        <div><h1 style="margin-bottom:.2rem">Programa: {prog["numero_programa"]}</h1>
        <span class="badge badge-info">{prog["estado"]}</span></div>
        <div>
            <a href="/programa/editar/{prog_id}" class="btn btn-outline">✏️ Editar Programa</a>
            <a href="/programa/{prog["id"]}/pdf" class="btn btn-primary btn-sm">Descargar PDF</a>
            <a href="/programa/{prog["id"]}/excel" class="btn btn-success btn-sm">Descargar Excel</a>
            <a href="/programas" class="btn btn-outline">← Volver</a>
        </div></div></div>
        <div class="card"><h2>Puntos</h2>
        <p style="font-size:.8rem;color:#64748b;margin-bottom:.5rem">Puedes eliminar un punto si fue un error, siempre que aun no tenga orden de corte.</p>
        <table><thead><tr><th>Punto</th><th>Modelo</th><th>Color</th><th>Tallas</th><th>Trazo</th><th>Orden</th><th></th></tr></thead>
        <tbody>{rows or "<tr><td colspan=7>Sin puntos</td></tr>"}</tbody></table></div>'''
    return page(f"Programa {prog['numero_programa']}", body, session)




@app.route("/programa/<int:prog_id>/pdf")
@login_required
def programa_pdf(prog_id):
    """Genera HTML imprimible del programa de corte (el navegador lo convierte a PDF)."""
    conn = get_db(); cur = dcur(conn)
    cur.execute(f"SELECT * FROM programas WHERE id={ph()}", (prog_id,))
    prog = cur.fetchone()
    if not prog:
        conn.close()
        return redirect(url_for("programas"))
    cur.execute(f"SELECT * FROM puntos WHERE programa_id={ph()} ORDER BY id", (prog_id,))
    puntos = cur.fetchall()
    conn.close()

    num = prog.get("numero_programa") or str(prog_id)
    rows = ""
    total_gen = 0
    for p in puntos:
        try:
            tallas = json.loads(p.get("tallas_json") or "{}")
        except Exception:
            tallas = {}
        tallas_txt = " | ".join("%s: %s" % (k, v) for k, v in tallas.items()) or "-"
        try:
            tot = sum(int(v) for v in tallas.values() if str(v).isdigit())
        except Exception:
            tot = 0
        total_gen += tot
        rows += "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td style='text-align:right'>%s</td></tr>" % (
            p.get("punto") or "", p.get("modelo") or "", p.get("color") or "", tallas_txt, tot
        )

    html = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<title>Programa %s</title>
<style>
body{font-family:Arial,sans-serif;margin:20px;color:#1e293b}
h1{color:#0f2744;margin-bottom:4px}
.meta{color:#64748b;font-size:14px;margin-bottom:16px}
table{width:100%%;border-collapse:collapse;font-size:13px}
th{background:#0f2744;color:#fff;padding:8px;text-align:left}
td{border:1px solid #e2e8f0;padding:6px}
tr:nth-child(even){background:#f8fafc}
.total{font-weight:bold;background:#e2e8f0}
@media print { .no-print{display:none} }
</style>
</head><body>
<div class="no-print" style="margin-bottom:12px">
<button onclick="window.print()" style="padding:8px 16px;background:#4f46e5;color:#fff;border:none;border-radius:6px;cursor:pointer">Imprimir / Guardar PDF</button>
<a href="/programa/%s" style="margin-left:10px;color:#4f46e5">Volver</a>
</div>
<h1>PROGRAMA DE CORTE</h1>
<div class="meta">Programa: <strong>%s</strong> &nbsp;|&nbsp; Fecha: %s &nbsp;|&nbsp; Estado: %s</div>
%s
<table>
<thead><tr><th>Punto</th><th>Modelo</th><th>Color</th><th>Tallas / Cantidades</th><th>Total</th></tr></thead>
<tbody>
%s
<tr class="total"><td colspan="4">TOTAL PIEZAS</td><td style="text-align:right">%s</td></tr>
</tbody>
</table>
<p style="margin-top:16px;font-size:12px;color:#64748b">Documento para preparacion de corte. Generado desde Sistema de Produccion.</p>
</body></html>""" % (
        num, prog_id, num, now_mx().strftime("%d/%m/%Y"), prog.get("estado") or "-",
        ("<p><em>%s</em></p>" % prog.get("observaciones")) if prog.get("observaciones") else "",
        rows or "<tr><td colspan=5>Sin puntos</td></tr>", total_gen
    )
    from flask import Response
    return Response(html, mimetype="text/html")


@app.route("/programa/<int:prog_id>/excel")
@login_required
def programa_excel(prog_id):
    """Descarga el programa de corte en Excel (.xlsx)."""
    from io import BytesIO
    conn = get_db(); cur = dcur(conn)
    cur.execute(f"SELECT * FROM programas WHERE id={ph()}", (prog_id,))
    prog = cur.fetchone()
    if not prog:
        conn.close()
        return redirect(url_for("programas"))
    cur.execute(f"SELECT * FROM puntos WHERE programa_id={ph()} ORDER BY id", (prog_id,))
    puntos = cur.fetchall()
    conn.close()

    num = prog.get("numero_programa") or str(prog_id)
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
        wb = Workbook()
        ws = wb.active
        ws.title = "Programa de Corte"
        # Encabezado
        ws["A1"] = "PROGRAMA DE CORTE"
        ws["A1"].font = Font(bold=True, size=14, color="0F2744")
        ws["A2"] = "Programa:"
        ws["B2"] = str(num)
        ws["A3"] = "Fecha:"
        ws["B3"] = now_mx().strftime("%d/%m/%Y")
        ws["A4"] = "Estado:"
        ws["B4"] = prog.get("estado") or "-"
        if prog.get("observaciones"):
            ws["A5"] = "Observaciones:"
            ws["B5"] = prog.get("observaciones")
        # Columnas
        headers = ["Punto", "Modelo", "Color", "Tallas / Cantidades", "Total piezas"]
        start_row = 7
        thin = Border(
            left=Side(style="thin", color="CBD5E1"),
            right=Side(style="thin", color="CBD5E1"),
            top=Side(style="thin", color="CBD5E1"),
            bottom=Side(style="thin", color="CBD5E1"),
        )
        header_fill = PatternFill("solid", fgColor="0F2744")
        header_font = Font(bold=True, color="FFFFFF")
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=start_row, column=col, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")
            cell.border = thin
        total_gen = 0
        row = start_row + 1
        for p in puntos:
            try:
                tallas = json.loads(p.get("tallas_json") or "{}")
            except Exception:
                tallas = {}
            tallas_txt = " | ".join("%s: %s" % (k, v) for k, v in tallas.items()) or "-"
            try:
                tot = sum(int(v) for v in tallas.values() if str(v).isdigit())
            except Exception:
                tot = 0
            total_gen += tot
            vals = [p.get("punto") or "", p.get("modelo") or "", p.get("color") or "", tallas_txt, tot]
            for col, v in enumerate(vals, 1):
                cell = ws.cell(row=row, column=col, value=v)
                cell.border = thin
                if col == 5:
                    cell.alignment = Alignment(horizontal="right")
            row += 1
        # Total
        ws.cell(row=row, column=4, value="TOTAL").font = Font(bold=True)
        cell_tot = ws.cell(row=row, column=5, value=total_gen)
        cell_tot.font = Font(bold=True)
        cell_tot.alignment = Alignment(horizontal="right")
        for col in range(1, 6):
            ws.cell(row=row, column=col).border = thin
            ws.cell(row=row, column=col).fill = PatternFill("solid", fgColor="E2E8F0")
        # Anchos
        ws.column_dimensions["A"].width = 12
        ws.column_dimensions["B"].width = 32
        ws.column_dimensions["C"].width = 18
        ws.column_dimensions["D"].width = 40
        ws.column_dimensions["E"].width = 14
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        from flask import Response
        return Response(
            buf.getvalue(),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=Programa_%s.xlsx" % str(num).replace(" ", "_")},
        )
    except Exception as e:
        # Fallback CSV si no hay openpyxl
        import csv
        from io import StringIO
        out = StringIO()
        w = csv.writer(out)
        w.writerow(["PROGRAMA DE CORTE"])
        w.writerow(["Programa", num])
        w.writerow(["Fecha", now_mx().strftime("%d/%m/%Y")])
        w.writerow(["Estado", prog.get("estado") or "-"])
        w.writerow([])
        w.writerow(["Punto", "Modelo", "Color", "Tallas / Cantidades", "Total piezas"])
        total_gen = 0
        for p in puntos:
            try:
                tallas = json.loads(p.get("tallas_json") or "{}")
            except Exception:
                tallas = {}
            tallas_txt = " | ".join("%s: %s" % (k, v) for k, v in tallas.items()) or "-"
            try:
                tot = sum(int(v) for v in tallas.values() if str(v).isdigit())
            except Exception:
                tot = 0
            total_gen += tot
            w.writerow([p.get("punto") or "", p.get("modelo") or "", p.get("color") or "", tallas_txt, tot])
        w.writerow(["", "", "", "TOTAL", total_gen])
        data = "\ufeff" + out.getvalue()  # BOM para Excel
        from flask import Response
        return Response(
            data.encode("utf-8"),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=Programa_%s.csv" % str(num).replace(" ", "_")},
        )


@app.route("/punto/eliminar/<int:punto_id>", methods=["POST"])
@login_required
@edit_required
def eliminar_punto(punto_id):
    """Elimina un punto del programa si no tiene orden asignada."""
    conn = get_db(); cur = dcur(conn)
    cur.execute(f"SELECT * FROM puntos WHERE id={ph()}", (punto_id,))
    p = cur.fetchone()
    if not p:
        conn.close()
        return redirect(url_for("programas"))
    prog_id = p.get("programa_id")
    if p.get("orden_id"):
        conn.close()
        return page(
            "No se puede eliminar",
            '<div class="alert alert-err">Este punto ya tiene una orden de corte asignada. '
            "No se puede eliminar.</div>"
            f'<a href="/programa/{prog_id}" class="btn btn-outline">Volver al programa</a>',
            session,
        )
    try:
        cur.execute(f"SELECT id, numero_orden FROM ordenes WHERE punto_id={ph()} LIMIT 1", (punto_id,))
        ord_ref = cur.fetchone()
    except Exception:
        ord_ref = None
    if ord_ref:
        conn.close()
        num = ord_ref.get("numero_orden") if isinstance(ord_ref, dict) else (ord_ref[1] if len(ord_ref) > 1 else "?")
        return page(
            "No se puede eliminar",
            f'<div class="alert alert-err">Existe la orden <strong>{num}</strong> ligada a este punto.</div>'
            f'<a href="/programa/{prog_id}" class="btn btn-outline">Volver al programa</a>',
            session,
        )
    try:
        if USE_POSTGRES:
            cur.execute("DELETE FROM puntos WHERE id=%s", (punto_id,))
        else:
            cur.execute("DELETE FROM puntos WHERE id=?", (punto_id,))
        conn.commit()
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        conn.close()
        return page(
            "Error",
            f'<div class="alert alert-err">No se pudo eliminar: {e}</div>'
            f'<a href="/programa/{prog_id}" class="btn btn-outline">Volver</a>',
            session,
        )
    conn.close()
    return redirect(url_for("ver_programa", prog_id=prog_id))


@app.route("/trazo/<int:punto_id>", methods=["GET","POST"])
@login_required
@edit_required
def trazo_punto(punto_id):
    conn = get_db(); cur = dcur(conn)
    cur.execute(f"SELECT p.*, pr.numero_programa, pr.id as prog_id FROM puntos p JOIN programas pr ON pr.id=p.programa_id WHERE p.id={ph()}", (punto_id,))
    punto = cur.fetchone(); conn.close()
    if not punto: return redirect(url_for("programas"))
    if request.method == "POST":
        user = session.get("nombre") or session.get("usuario")
        obs = request.form.get("observaciones","").strip()
        fecha = now_mx().strftime("%Y-%m-%d")
        conn = get_db(); cur = conn.cursor()
        if USE_POSTGRES:
            cur.execute("UPDATE puntos SET trazo_confirmado=1,trazo_usuario=%s,trazo_fecha=%s,trazo_obs=%s,estado='Trazo Listo' WHERE id=%s",
                        (user,fecha,obs,punto_id))
        else:
            cur.execute("UPDATE puntos SET trazo_confirmado=1,trazo_usuario=?,trazo_fecha=?,trazo_obs=?,estado='Trazo Listo' WHERE id=?",
                        (user,fecha,obs,punto_id))
        conn.commit(); conn.close()
        return redirect(url_for("ver_programa", prog_id=punto["prog_id"]))
    body = f'''<div class="card"><h1>Confirmar Trazo</h1>
        <p>Programa <strong>{punto["numero_programa"]}</strong> · Punto <strong>{punto["punto"]}</strong> · {punto["modelo"]} / {punto["color"]}</p>
        <form method="POST" style="margin-top:1rem"><label>Observaciones</label>
        <textarea name="observaciones" rows="2">{punto.get("trazo_obs") or ""}</textarea>
        <button type="submit" class="btn btn-success">Confirmar Trazo</button>
        <a href="/programa/{punto["prog_id"]}" class="btn btn-outline">Cancelar</a></form></div>'''
    return page("Trazo", body, session)


@app.route("/corte/desde-punto/<int:punto_id>", methods=["GET","POST"])
@login_required
@edit_required
def corte_desde_punto(punto_id):
    conn = get_db(); cur = dcur(conn)
    cur.execute(f"SELECT p.*, pr.numero_programa, pr.id as prog_id FROM puntos p JOIN programas pr ON pr.id=p.programa_id WHERE p.id={ph()}", (punto_id,))
    punto = cur.fetchone(); conn.close()
    if not punto: return redirect(url_for("programas"))
    try: tallas = json.loads(punto["tallas_json"] or "{}")
    except: tallas = {}
    prog_piezas = sum(int(v) for v in tallas.values() if str(v).isdigit())
    if request.method == "POST":
        num = request.form.get("numero_orden","").strip()
        p_prog = int(request.form.get("piezas_programadas") or prog_piezas)
        p_cort = int(request.form.get("piezas_cortadas") or 0)
        f_ini = request.form.get("fecha_inicio_corte","").strip()
        f_fin = request.form.get("fecha_final_corte","").strip()
        f_tamp = request.form.get("fecha_tampografia","").strip()
        tamp = request.form.get("tampografia_lista","No")
        user = session.get("nombre") or session.get("usuario")
        if not num: return redirect(url_for("corte_desde_punto", punto_id=punto_id))
        conn = get_db(); cur = conn.cursor()
        try:
            if USE_POSTGRES:
                cur.execute("""INSERT INTO ordenes (numero_orden,punto_id,programa_id,tipo,modelo,color,tallas_json,
                    piezas_programadas,piezas_cortadas,fecha_inicio_corte,fecha_final_corte,fecha_tampografia,
                    tampografia_lista,estado_actual,creado_por)
                    VALUES (%s,%s,%s,'Programa',%s,%s,%s,%s,%s,%s,%s,%s,%s,'Corte',%s) RETURNING id""",
                    (num,punto_id,punto["prog_id"],punto["modelo"],punto["color"],punto["tallas_json"],
                     p_prog,p_cort,f_ini,f_fin,f_tamp,tamp,user))
                oid = cur.fetchone()[0]
                cur.execute("UPDATE puntos SET orden_id=%s,estado='Con Orden' WHERE id=%s",(oid,punto_id))
            else:
                cur.execute("""INSERT INTO ordenes (numero_orden,punto_id,programa_id,tipo,modelo,color,tallas_json,
                    piezas_programadas,piezas_cortadas,fecha_inicio_corte,fecha_final_corte,fecha_tampografia,
                    tampografia_lista,estado_actual,creado_por)
                    VALUES (?,?,?,'Programa',?,?,?,?,?,?,?,?,?,'Corte',?)""",
                    (num,punto_id,punto["prog_id"],punto["modelo"],punto["color"],punto["tallas_json"],
                     p_prog,p_cort,f_ini,f_fin,f_tamp,tamp,user))
                oid = cur.lastrowid
                cur.execute("UPDATE puntos SET orden_id=?,estado='Con Orden' WHERE id=?",(oid,punto_id))
            conn.commit()
            crear_notificacion(oid, num, "Nueva orden creada desde programa")
            return redirect(url_for("ver_orden", orden_id=oid))
        except Exception as e:
            conn.rollback()
            return page("Error", f'<div class="alert alert-err">{e}</div>', session)
        finally:
            conn.close()
    th = " ".join(f'<span class="badge badge-info">{k}:{v}</span>' for k,v in tallas.items())
    body = f'''<div class="card"><h1>Asignar Orden (Corte)</h1>
        <p>Programa <strong>{punto["numero_programa"]}</strong> · Punto <strong>{punto["punto"]}</strong></p>
        <p>{punto["modelo"]} / {punto["color"]} · {th}</p>
        <form method="POST" style="margin-top:1rem">
            <label>Número de Orden *</label><input name="numero_orden" required placeholder="OP-2026-050">
            <div class="form-row">
                <div><label>Piezas Programadas</label><input type="number" name="piezas_programadas" value="{prog_piezas}" min="0"></div>
                <div><label>Piezas Cortadas</label><input type="number" name="piezas_cortadas" value="0" min="0"></div>
            </div>
            <div class="form-row">
                <div><label>Fecha Inicio Corte</label><input type="date" name="fecha_inicio_corte"></div>
                <div><label>Fecha Final Corte</label><input type="date" name="fecha_final_corte"></div>
                <div><label>Fecha Tampografía</label><input type="date" name="fecha_tampografia"></div>
            </div>
            <label>¿Tampografía lista?</label>
            <select name="tampografia_lista"><option value="No">No</option><option value="Si">Sí</option></select>
            <button type="submit" class="btn btn-primary">Crear Orden</button>
            <a href="/programa/{punto["prog_id"]}" class="btn btn-outline">Cancelar</a>
        </form></div>'''
    return page("Asignar Orden", body, session)


@app.route("/orden/especial", methods=["GET","POST"])
@login_required
@edit_required
def orden_especial():
    if request.method == "POST":
        num = request.form.get("numero_orden","").strip()
        modelo = request.form.get("modelo","").strip()
        color = request.form.get("color","").strip()
        p_prog = int(request.form.get("piezas_programadas") or 0)
        p_cort = int(request.form.get("piezas_cortadas") or 0)
        f_ini = request.form.get("fecha_inicio_corte","").strip()
        f_fin = request.form.get("fecha_final_corte","").strip()
        f_tamp = request.form.get("fecha_tampografia","").strip()
        tamp = request.form.get("tampografia_lista","No")
        user = session.get("nombre") or session.get("usuario")
        if not num: return redirect(url_for("orden_especial"))
        conn = get_db(); cur = conn.cursor()
        try:
            if USE_POSTGRES:
                cur.execute("""INSERT INTO ordenes (numero_orden,tipo,modelo,color,piezas_programadas,piezas_cortadas,
                    fecha_inicio_corte,fecha_final_corte,fecha_tampografia,tampografia_lista,estado_actual,creado_por)
                    VALUES (%s,'Especial',%s,%s,%s,%s,%s,%s,%s,%s,'Corte',%s) RETURNING id""",
                    (num,modelo,color,p_prog,p_cort,f_ini,f_fin,f_tamp,tamp,user))
                oid = cur.fetchone()[0]
            else:
                cur.execute("""INSERT INTO ordenes (numero_orden,tipo,modelo,color,piezas_programadas,piezas_cortadas,
                    fecha_inicio_corte,fecha_final_corte,fecha_tampografia,tampografia_lista,estado_actual,creado_por)
                    VALUES (?,'Especial',?,?,?,?,?,?,?,?,'Corte',?)""",
                    (num,modelo,color,p_prog,p_cort,f_ini,f_fin,f_tamp,tamp,user))
                oid = cur.lastrowid
            conn.commit()
            crear_notificacion(oid, num, "Nueva orden creada desde programa")
            return redirect(url_for("ver_orden", orden_id=oid))
        except Exception as e:
            conn.rollback()
            return page("Error", f'<div class="alert alert-err">{e}</div>', session)
        finally:
            conn.close()
    body = '''<div class="card"><h1>Pedido Especial (sin programa)</h1>
        <form method="POST">
            <label>Número de Orden *</label><input name="numero_orden" required>
            <div class="form-row"><div><label>Modelo</label><input name="modelo"></div>
            <div><label>Color</label><input name="color"></div></div>
            <div class="form-row">
                <div><label>Piezas Programadas</label><input type="number" name="piezas_programadas" value="0" min="0"></div>
                <div><label>Piezas Cortadas</label><input type="number" name="piezas_cortadas" value="0" min="0"></div>
            </div>
            <div class="form-row">
                <div><label>Inicio Corte</label><input type="date" name="fecha_inicio_corte"></div>
                <div><label>Final Corte</label><input type="date" name="fecha_final_corte"></div>
                <div><label>Tampografía</label><input type="date" name="fecha_tampografia"></div>
            </div>
            <label>¿Tampografía lista?</label>
            <select name="tampografia_lista"><option value="No">No</option><option value="Si">Sí</option></select>
            <button type="submit" class="btn btn-primary">Crear</button>
            <a href="/" class="btn btn-outline">Cancelar</a>
        </form></div>'''
    return page("Especial", body, session)



def filtros_ordenes_from_request():
    """Lee query params de consulta de ordenes (combinables)."""
    return {
        "orden": (request.args.get("orden") or "").strip(),
        "modelo": (request.args.get("modelo") or "").strip(),
        "color": (request.args.get("color") or "").strip(),
        "tipo": (request.args.get("tipo") or "").strip(),  # Programa | Especial | ""
        "maquilero": (request.args.get("maquilero") or "").strip(),
        "ubicacion": (request.args.get("ubicacion") or "").strip(),  # Maquila | Planta | ""
        "estado": (request.args.get("estado") or "").strip(),
        "cerrada": (request.args.get("cerrada") or "").strip(),  # abiertas | cerradas | ""
        "fecha_desde": (request.args.get("fecha_desde") or "").strip(),
        "fecha_hasta": (request.args.get("fecha_hasta") or "").strip(),
        "fecha_campo": (request.args.get("fecha_campo") or "fecha_salida_maquila").strip(),
    }

def build_ordenes_filter_sql(f):
    """Construye WHERE + params a partir de filtros. Retorna (sql_where, params)."""
    sql = " WHERE 1=1"
    params = []
    # orden parcial
    if f.get("orden"):
        if USE_POSTGRES:
            sql += " AND CAST(numero_orden AS TEXT) ILIKE " + ph()
        else:
            sql += " AND CAST(numero_orden AS TEXT) LIKE " + ph()
        params.append("%" + f["orden"] + "%")
    if f.get("modelo"):
        if USE_POSTGRES:
            sql += " AND modelo ILIKE " + ph()
            params.append("%" + f["modelo"] + "%")
        else:
            sql += " AND lower(COALESCE(modelo,'')) LIKE " + ph()
            params.append("%" + f["modelo"].lower() + "%")
    if f.get("color"):
        if USE_POSTGRES:
            sql += " AND color ILIKE " + ph()
            params.append("%" + f["color"] + "%")
        else:
            sql += " AND lower(COALESCE(color,'')) LIKE " + ph()
            params.append("%" + f["color"].lower() + "%")
    if f.get("tipo"):
        # Especial / Programa (parcial por si hay variantes)
        t = f["tipo"].lower()
        if USE_POSTGRES:
            sql += " AND lower(COALESCE(tipo,'')) LIKE " + ph()
            params.append("%" + t + "%")
        else:
            sql += " AND lower(COALESCE(tipo,'')) LIKE " + ph()
            params.append("%" + t + "%")
    if f.get("maquilero"):
        if USE_POSTGRES:
            sql += " AND maquilero ILIKE " + ph()
            params.append("%" + f["maquilero"] + "%")
        else:
            sql += " AND lower(COALESCE(maquilero,'')) LIKE " + ph()
            params.append("%" + f["maquilero"].lower() + "%")
    # Ubicacion: Maquila vs Planta
    ubi = (f.get("ubicacion") or "").strip().lower()
    if ubi == "maquila":
        sql += " AND (lower(COALESCE(ubicacion,'')) = 'maquila' OR estado_actual IN ('Enviado_Maquila','En_Maquila','Entregado_Parcial','Terminado'))"
    elif ubi == "planta":
        sql += " AND (lower(COALESCE(ubicacion,'')) != 'maquila' OR ubicacion IS NULL OR ubicacion = '')"
        sql += " AND (estado_actual IS NULL OR estado_actual NOT IN ('Enviado_Maquila','En_Maquila'))"
    if f.get("estado"):
        sql += " AND estado_actual = " + ph()
        params.append(f["estado"])
    # cerrada aduana
    cerr = (f.get("cerrada") or "").strip().lower()
    if cerr == "abiertas":
        sql += " AND (orden_cerrada IS NULL OR orden_cerrada = '' OR lower(orden_cerrada) IN ('no','0','false'))"
        sql += " AND NOT (lower(COALESCE(aduana_entrega_ok,'')) IN ('si','sí','yes') AND lower(COALESCE(aduana_pasos_ok,'')) IN ('si','sí','yes'))"
    elif cerr == "cerradas":
        sql += " AND (lower(COALESCE(orden_cerrada,'')) IN ('si','sí','yes','1','true')"
        sql += " OR (lower(COALESCE(aduana_entrega_ok,'')) IN ('si','sí','yes') AND lower(COALESCE(aduana_pasos_ok,'')) IN ('si','sí','yes')))"
    # fechas
    campo = f.get("fecha_campo") or "fecha_salida_maquila"
    allowed = {
        "fecha_salida_maquila", "fecha_entrega_programada", "fecha_entrega_maquila",
        "fecha_final_corte", "fecha_inicio_corte", "fecha_tampografia"
    }
    if campo not in allowed:
        campo = "fecha_salida_maquila"
    if f.get("fecha_desde"):
        sql += " AND " + campo + " IS NOT NULL AND " + campo + " != '' AND " + campo + " >= " + ph()
        params.append(f["fecha_desde"][:10])
    if f.get("fecha_hasta"):
        sql += " AND " + campo + " IS NOT NULL AND " + campo + " != '' AND " + campo + " <= " + ph()
        params.append(f["fecha_hasta"][:10])
    return sql, params

def query_ordenes_filtradas(f, limit=None):
    conn = get_db(); cur = dcur(conn)
    where, params = build_ordenes_filter_sql(f)
    sql = "SELECT * FROM ordenes" + where + " ORDER BY id DESC"
    if limit:
        sql += " LIMIT " + str(int(limit))
    if params:
        cur.execute(sql, tuple(params))
    else:
        cur.execute(sql)
    rows = cur.fetchall() or []
    # distincts for selects
    cur.execute("SELECT DISTINCT modelo FROM ordenes WHERE modelo IS NOT NULL AND modelo != '' ORDER BY modelo")
    modelos = [r["modelo"] if isinstance(r, dict) else r[0] for r in (cur.fetchall() or [])]
    cur.execute("SELECT DISTINCT color FROM ordenes WHERE color IS NOT NULL AND color != '' ORDER BY color")
    colores = [r["color"] if isinstance(r, dict) else r[0] for r in (cur.fetchall() or [])]
    cur.execute("SELECT DISTINCT maquilero FROM ordenes WHERE maquilero IS NOT NULL AND maquilero != '' ORDER BY maquilero")
    maquileros = [r["maquilero"] if isinstance(r, dict) else r[0] for r in (cur.fetchall() or [])]
    conn.close()
    return rows, modelos, colores, maquileros

def html_filtros_ordenes(f, modelos, colores, maquileros, action="/ordenes", extra_btns=""):
    def opt(lista, sel):
        h = '<option value="">Todos</option>'
        for v in lista:
            s = " selected" if str(v) == str(sel) else ""
            h += '<option value="%s"%s>%s</option>' % (v, s, v)
        return h
    estados = ["En_Tendido","En_Corte","Listo_Taller","Enviado_Maquila","Entregado_Parcial","Terminado","Corte","Habilitado","En_Maquila"]
    est_opts = '<option value="">Todos</option>' + "".join(
        '<option value="%s"%s>%s</option>' % (e, " selected" if e == f.get("estado") else "", e) for e in estados)
    tipo_opts = (
        '<option value="">Todos</option>'
        '<option value="Programa"%s>Programa</option>'
        '<option value="Especial"%s>Especial</option>'
    ) % (" selected" if f.get("tipo") == "Programa" else "", " selected" if f.get("tipo") == "Especial" else "")
    ubi_opts = (
        '<option value="">Todas</option>'
        '<option value="Planta"%s>En planta</option>'
        '<option value="Maquila"%s>En maquila</option>'
    ) % (" selected" if f.get("ubicacion") == "Planta" else "", " selected" if f.get("ubicacion") == "Maquila" else "")
    cerr_opts = (
        '<option value="">Todas</option>'
        '<option value="abiertas"%s>Solo abiertas</option>'
        '<option value="cerradas"%s>Solo cerradas (aduana)</option>'
    ) % (" selected" if f.get("cerrada") == "abiertas" else "", " selected" if f.get("cerrada") == "cerradas" else "")
    fc = f.get("fecha_campo") or "fecha_salida_maquila"
    campos_fecha = [
        ("fecha_salida_maquila", "Salida a maquila"),
        ("fecha_entrega_programada", "Entrega programada"),
        ("fecha_entrega_maquila", "Entrega real"),
        ("fecha_final_corte", "Fin de corte"),
        ("fecha_inicio_corte", "Inicio corte"),
        ("fecha_tampografia", "Tampografia"),
    ]
    fc_opts = "".join(
        '<option value="%s"%s>%s</option>' % (k, " selected" if fc == k else "", lab) for k, lab in campos_fecha
    )
    # qs for export
    from urllib.parse import urlencode
    qs = urlencode({k: v for k, v in f.items() if v})
    export_btn = '<a class="btn btn-outline btn-sm" href="/consultas/export?' + qs + '">Exportar CSV</a>'
    return (
        '<div class="card"><h2>Filtros de consulta</h2>'
        '<p style="font-size:.82rem;color:#64748b;margin-bottom:.6rem">Combina varios criterios a la vez (ej. Especial + maquilero, modelo + color, en planta…).</p>'
        '<form method="GET" action="' + action + '">'
        '<div class="form-row">'
        '<div><label>No. orden (parcial)</label><input name="orden" value="' + (f.get("orden") or "") + '" placeholder="Ej. 405"></div>'
        '<div><label>Modelo</label><select name="modelo">' + opt(modelos, f.get("modelo")) + '</select></div>'
        '<div><label>Color</label><select name="color">' + opt(colores, f.get("color")) + '</select></div>'
        '<div><label>Tipo</label><select name="tipo">' + tipo_opts + '</select></div>'
        '</div>'
        '<div class="form-row">'
        '<div><label>Maquilero</label><select name="maquilero">' + opt(maquileros, f.get("maquilero")) + '</select></div>'
        '<div><label>Ubicacion</label><select name="ubicacion">' + ubi_opts + '</select></div>'
        '<div><label>Estado proceso</label><select name="estado">' + est_opts + '</select></div>'
        '<div><label>Cierre aduana</label><select name="cerrada">' + cerr_opts + '</select></div>'
        '</div>'
        '<div class="form-row">'
        '<div><label>Campo de fecha</label><select name="fecha_campo">' + fc_opts + '</select></div>'
        '<div><label>Desde</label><input type="date" name="fecha_desde" value="' + (f.get("fecha_desde") or "") + '"></div>'
        '<div><label>Hasta</label><input type="date" name="fecha_hasta" value="' + (f.get("fecha_hasta") or "") + '"></div>'
        '</div>'
        '<div style="display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.5rem">'
        '<button type="submit" class="btn btn-primary">Buscar</button> '
        '<a href="' + action + '" class="btn btn-outline">Limpiar</a> '
        + export_btn + " " + extra_btns +
        '</div></form></div>'
    )

def html_tabla_ordenes(ordenes, mostrar_extra=True):
    rows = ""
    for o in ordenes:
        ubi = o.get("ubicacion") or "Taller"
        grupo = "Maquila" if (str(ubi).lower() == "maquila" or (o.get("estado_actual") or "") in ("Enviado_Maquila", "En_Maquila", "Entregado_Parcial", "Terminado")) else "Planta"
        cerr = "Si" if orden_cerrada_por_aduana(o) else "No"
        rows += (
            "<tr>"
            "<td><strong>" + str(o.get("numero_orden") or "") + "</strong></td>"
            "<td>" + str(o.get("tipo") or "-") + "</td>"
            "<td>" + str(o.get("modelo") or "-") + "</td>"
            "<td>" + str(o.get("color") or "-") + "</td>"
            "<td>" + str(o.get("maquilero") or "-") + "</td>"
            "<td>" + str(o.get("piezas_programadas") or 0) + "</td>"
            "<td>" + str(o.get("piezas_cortadas") or 0) + "</td>"
            "<td>" + badge_ubicacion(o.get("ubicacion")) + "<br><small style='color:#64748b'>" + grupo + "</small></td>"
            "<td>" + badge_estado(o.get("estado_actual")) + "</td>"
            + ("<td>" + cerr + "</td>" if mostrar_extra else "")
            + ("<td>" + str(o.get("fecha_salida_maquila") or "—") + "</td>" if mostrar_extra else "")
            + ("<td>" + str(o.get("fecha_entrega_programada") or "—") + "</td>" if mostrar_extra else "")
            + '<td><a href="/orden/' + str(o.get("id")) + '" class="btn btn-outline btn-sm">Ver</a></td></tr>'
        )
    head = (
        "<th>Orden</th><th>Tipo</th><th>Modelo</th><th>Color</th><th>Maquilero</th>"
        "<th>Prog.</th><th>Cortadas</th><th>Ubicacion</th><th>Estado</th>"
        + ("<th>Cerrada</th><th>Salida</th><th>Ent. prog.</th>" if mostrar_extra else "")
        + "<th></th>"
    )
    if not rows:
        return '<p style="color:#64748b">Sin ordenes con esos filtros.</p>'
    return '<div style="overflow-x:auto"><table style="font-size:.8rem"><thead><tr>' + head + '</tr></thead><tbody>' + rows + '</tbody></table></div>'


@app.route("/ordenes")
@login_required
def lista_ordenes():
    f = filtros_ordenes_from_request()
    ordenes, modelos, colores, maquileros = query_ordenes_filtradas(f, limit=200)
    btn = '<a href="/orden/especial" class="btn btn-warning">+ Especial</a> ' if can_edit() else ""
    btn += '<a href="/consultas" class="btn btn-outline">Consultas avanzadas</a>'
    body = (
        '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.55rem">'
        '<h1 style="margin:0">Ordenes</h1><div>' + btn + '</div></div></div>'
        + html_filtros_ordenes(f, modelos, colores, maquileros, action="/ordenes")
        + '<div class="card"><p style="color:#64748b;margin-bottom:.5rem"><strong>' + str(len(ordenes)) + '</strong> resultado(s)</p>'
        + html_tabla_ordenes(ordenes) + '</div>'
    )
    return page("Ordenes", body, session)




@app.route("/consultas")
@login_required
def consultas():
    f = filtros_ordenes_from_request()
    ordenes, modelos, colores, maquileros = query_ordenes_filtradas(f, limit=300)
    # resumen por ubicacion
    n_planta = n_maq = 0
    for o in ordenes:
        ubi = (o.get("ubicacion") or "").lower()
        est = o.get("estado_actual") or ""
        if ubi == "maquila" or est in ("Enviado_Maquila", "En_Maquila", "Entregado_Parcial", "Terminado"):
            n_maq += 1
        else:
            n_planta += 1
    body = (
        '<div class="card"><h1>Consultas de ordenes</h1>'
        '<p style="color:#64748b">Busca combinando orden, modelo, color, tipo, maquilero, ubicacion (planta/maquila), fechas y cierre.</p></div>'
        + html_filtros_ordenes(f, modelos, colores, maquileros, action="/consultas",
            extra_btns='<a href="/ordenes" class="btn btn-outline btn-sm">Ir a Ordenes</a>')
        + '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:.75rem;margin-bottom:1rem">'
        '<div class="card" style="margin:0;text-align:center;padding:1rem"><div style="font-size:1.4rem;font-weight:700">' + str(len(ordenes)) + '</div>'
        '<div style="font-size:.75rem;color:#64748b">TOTAL</div></div>'
        '<div class="card" style="margin:0;text-align:center;padding:1rem"><div style="font-size:1.4rem;font-weight:700">' + str(n_planta) + '</div>'
        '<div style="font-size:.75rem;color:#64748b">EN PLANTA</div></div>'
        '<div class="card" style="margin:0;text-align:center;padding:1rem"><div style="font-size:1.4rem;font-weight:700">' + str(n_maq) + '</div>'
        '<div style="font-size:.75rem;color:#64748b">EN MAQUILA</div></div>'
        '</div>'
        + '<div class="card"><h2>Resultados</h2>' + html_tabla_ordenes(ordenes) + '</div>'
    )
    return page("Consultas", body, session)


@app.route("/consultas/export")
@login_required
def consultas_export():
    import csv
    import io
    f = filtros_ordenes_from_request()
    ordenes, _, _, _ = query_ordenes_filtradas(f, limit=2000)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "numero_orden", "tipo", "modelo", "color", "maquilero",
        "piezas_programadas", "piezas_cortadas", "ubicacion", "grupo",
        "estado_actual", "cerrada_aduana",
        "fecha_salida_maquila", "fecha_entrega_programada", "fecha_entrega_maquila",
        "fecha_inicio_corte", "fecha_final_corte", "tampografia_lista", "fecha_tampografia",
    ])
    for o in ordenes:
        ubi = o.get("ubicacion") or "Taller"
        grupo = "Maquila" if (str(ubi).lower() == "maquila" or (o.get("estado_actual") or "") in ("Enviado_Maquila", "En_Maquila", "Entregado_Parcial", "Terminado")) else "Planta"
        w.writerow([
            o.get("numero_orden"), o.get("tipo"), o.get("modelo"), o.get("color"), o.get("maquilero"),
            o.get("piezas_programadas"), o.get("piezas_cortadas"), o.get("ubicacion"), grupo,
            o.get("estado_actual"), "Si" if orden_cerrada_por_aduana(o) else "No",
            o.get("fecha_salida_maquila"), o.get("fecha_entrega_programada"), o.get("fecha_entrega_maquila"),
            o.get("fecha_inicio_corte"), o.get("fecha_final_corte"),
            o.get("tampografia_lista"), o.get("fecha_tampografia"),
        ])
    from flask import Response
    data = buf.getvalue()
    # BOM for Excel
    out = "\ufeff" + data
    return Response(
        out,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=consulta_ordenes.csv"}
    )



@app.route("/orden/<int:orden_id>", methods=["GET","POST"])
@login_required
def ver_orden(orden_id):
    conn = get_db(); cur = dcur(conn)
    cur.execute(f"SELECT * FROM ordenes WHERE id={ph()}", (orden_id,))
    o = cur.fetchone()
    tendidos = []
    try:
        cur.execute(f"SELECT * FROM tendidos WHERE orden_id={ph()} ORDER BY id", (orden_id,))
        tendidos = cur.fetchall() or []
    except Exception:
        tendidos = []
    conn.close()
    if not o: return redirect(url_for("lista_ordenes"))
    if request.method == "POST":
        if not can_edit():
            return page("Solo lectura",
                '<div class="alert alert-err">Tu usuario solo puede consultar. No tiene permisos para modificar.</div>'
                f'<a href="/orden/{orden_id}" class="btn btn-outline">Volver</a>', session)
        if orden_cerrada_por_aduana(o) and not is_admin_or_gerente():
            return page("Orden cerrada",
                '<div class="alert alert-err">Esta orden fue confirmada por Aduana. Solo Gerente o Admin pueden modificarla.</div>'
                f'<a href="/orden/{orden_id}" class="btn btn-outline">Volver</a>', session)
        accion = request.form.get("accion")
        user = session.get("nombre") or session.get("usuario")
        conn = get_db(); cur = conn.cursor()
        if accion == "numero":
            nuevo = request.form.get("numero_orden","").strip()
            if nuevo:
                try:
                    if USE_POSTGRES:
                        cur.execute("UPDATE ordenes SET numero_orden=%s WHERE id=%s", (nuevo, orden_id))
                    else:
                        cur.execute("UPDATE ordenes SET numero_orden=? WHERE id=?", (nuevo, orden_id))
                    conn.commit()
                except Exception as e:
                    conn.rollback()
                    conn.close()
                    return page("Error", f'<div class="alert alert-err">No se pudo cambiar el número: {e}<br>Posiblemente ya existe otra orden con ese número.</div><a href="/orden/{orden_id}" class="btn btn-outline">Volver</a>', session)
            conn.close()
            return redirect(url_for("ver_orden", orden_id=orden_id))
        if accion == "datos_orden":
            # Solo Admin / Gerente pueden cambiar modelo, color y tipo
            if not is_admin_or_gerente():
                conn.close()
                return page("No autorizado",
                    '<div class="alert alert-err">Solo Admin o Gerente pueden modificar modelo, color o tipo de la orden.</div>'
                    f'<a href="/orden/{orden_id}" class="btn btn-outline">Volver</a>', session)
            modelo = request.form.get("modelo", "").strip()
            color = request.form.get("color", "").strip()
            tipo = request.form.get("tipo", "").strip() or (o.get("tipo") or "Programa")
            if USE_POSTGRES:
                cur.execute(
                    "UPDATE ordenes SET modelo=%s, color=%s, tipo=%s WHERE id=%s",
                    (modelo, color, tipo, orden_id)
                )
            else:
                cur.execute(
                    "UPDATE ordenes SET modelo=?, color=?, tipo=? WHERE id=?",
                    (modelo, color, tipo, orden_id)
                )
            conn.commit()
            try:
                crear_notificacion(orden_id, o.get("numero_orden"),
                    "Modelo/color actualizado: %s / %s (%s)" % (modelo, color, tipo), user)
            except Exception:
                pass
            conn.close()
            return redirect(url_for("ver_orden", orden_id=orden_id))
        if accion == "corte":
            p_prog = int(request.form.get("piezas_programadas") or 0)
            p_cort = int(request.form.get("piezas_cortadas") or 0)
            try:
                bultos = int(request.form.get("bultos") or 0)
            except Exception:
                bultos = 0
            f_ini = request.form.get("fecha_inicio_corte","").strip()
            f_fin = request.form.get("fecha_final_corte","").strip()
            f_tamp = request.form.get("fecha_tampografia","").strip()
            tamp = request.form.get("tampografia_lista","No")
            # Al registrar corte sale de En_Tendido
            estado = "Listo_Taller" if (f_fin and p_cort > 0) else "En_Corte"
            try:
                if USE_POSTGRES:
                    cur.execute("ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS bultos INT DEFAULT 0")
                else:
                    try: cur.execute("ALTER TABLE ordenes ADD COLUMN bultos INTEGER DEFAULT 0")
                    except Exception: pass
            except Exception:
                pass
            if USE_POSTGRES:
                cur.execute("""UPDATE ordenes SET piezas_programadas=%s,piezas_cortadas=%s,bultos=%s,fecha_inicio_corte=%s,
                    fecha_final_corte=%s,fecha_tampografia=%s,tampografia_lista=%s,estado_actual=%s WHERE id=%s""",
                    (p_prog,p_cort,bultos,f_ini,f_fin,f_tamp,tamp,estado,orden_id))
            else:
                cur.execute("""UPDATE ordenes SET piezas_programadas=?,piezas_cortadas=?,bultos=?,fecha_inicio_corte=?,
                    fecha_final_corte=?,fecha_tampografia=?,tampografia_lista=?,estado_actual=? WHERE id=?""",
                    (p_prog,p_cort,bultos,f_ini,f_fin,f_tamp,tamp,estado,orden_id))


        elif accion == "bultos_aduana":
            if not (is_aduana() or is_admin_or_gerente() or can_edit()):
                conn.close()
                return page("No autorizado", '<div class="alert alert-err">Solo Aduana, Gerente o Admin pueden ajustar bultos.</div>'
                            f'<a href="/orden/{orden_id}" class="btn btn-outline">Volver</a>', session)
            try:
                bultos = int(request.form.get("bultos") or 0)
            except Exception:
                bultos = 0
            try:
                if USE_POSTGRES:
                    cur.execute("ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS bultos INT DEFAULT 0")
                    cur.execute("UPDATE ordenes SET bultos=%s WHERE id=%s", (bultos, orden_id))
                else:
                    try: cur.execute("ALTER TABLE ordenes ADD COLUMN bultos INTEGER DEFAULT 0")
                    except Exception: pass
                    cur.execute("UPDATE ordenes SET bultos=? WHERE id=?", (bultos, orden_id))
            except Exception as e:
                print("bultos aduana", e)

        elif accion == "habilitado":
            if USE_POSTGRES:
                cur.execute("UPDATE ordenes SET habilitado_estado=%s,habilitado_usuario=%s,habilitado_obs=%s,estado_actual='Habilitado' WHERE id=%s",
                            (request.form.get("habilitado_estado","Parcial"), user, request.form.get("habilitado_obs","").strip(), orden_id))
            else:
                cur.execute("UPDATE ordenes SET habilitado_estado=?,habilitado_usuario=?,habilitado_obs=?,estado_actual='Habilitado' WHERE id=?",
                            (request.form.get("habilitado_estado","Parcial"), user, request.form.get("habilitado_obs","").strip(), orden_id))
        elif accion == "maquila":
            ensure_tela_reposicion_cols(cur)
            maq = request.form.get("maquilero","").strip()
            f_sal = request.form.get("fecha_salida_maquila","").strip()
            f_ent = request.form.get("fecha_entrega_maquila","").strip()
            # Auto fecha entrega programada para Programa: +45 dias desde salida a maquila
            f_prog_auto = None
            tipo_ord = (o.get("tipo") or "Programa").strip()
            if tipo_ord.lower() == "programa" and f_sal:
                f_prog_auto = fecha_entrega_auto_programa(f_sal)
                # Solo auto si no hay fecha manual previa o si es la primera vez
                if not (o.get("fecha_entrega_programada") or "").strip():
                    pass  # will set below
                # Always recalculate for Programa when salida changes (user asked automatic)
                f_prog_auto = fecha_entrega_auto_programa(f_sal)
            p_env = int(request.form.get("piezas_enviadas") or 0)
            p_ent = int(request.form.get("piezas_entregadas") or 0)
            try:
                kg_sal = float(str(request.form.get("tela_reposicion_kg_salida") or "0").replace(",", "."))
            except Exception:
                kg_sal = float(o.get("tela_reposicion_kg_salida") or 0)
            try:
                kg_reg = float(str(request.form.get("tela_reposicion_kg_regreso") or "0").replace(",", "."))
            except Exception:
                kg_reg = float(o.get("tela_reposicion_kg_regreso") or 0)
            obs = request.form.get("maquila_obs","").strip()
            marcar = request.form.get("marcar_enviado")
            guardar_prog = request.form.get("guardar_programacion")
            # 1) Solo programar: maquilero + fecha salida, SIGUE EN TALLER
            if guardar_prog == "1" or (not marcar and not f_ent and p_ent == 0):
                estado = o.get("estado_actual") or "Listo_Taller"
                if estado in ("Enviado_Maquila", "Terminado", "Entregado_Parcial"):
                    ubi = o.get("ubicacion") or "Maquila"
                else:
                    ubi = "Taller"
                    if estado not in ("Listo_Taller", "En_Corte", "Corte", "Habilitado", "En_Tendido"):
                        estado = "Listo_Taller"
                if USE_POSTGRES:
                    cur.execute("""UPDATE ordenes SET maquilero=%s, fecha_salida_maquila=%s, piezas_enviadas=%s,
                        tela_reposicion_kg_salida=%s, maquila_usuario=%s, maquila_obs=%s, ubicacion=%s, estado_actual=%s WHERE id=%s""",
                        (maq, f_sal, p_env, kg_sal, user, obs, ubi, estado, orden_id))
                else:
                    cur.execute("""UPDATE ordenes SET maquilero=?, fecha_salida_maquila=?, piezas_enviadas=?,
                        tela_reposicion_kg_salida=?, maquila_usuario=?, maquila_obs=?, ubicacion=?, estado_actual=? WHERE id=?""",
                        (maq, f_sal, p_env, kg_sal, user, obs, ubi, estado, orden_id))
            elif marcar == "1":
                estado = "Enviado_Maquila"
                ubi = "Maquila"
                if not f_sal:
                    f_sal = now_mx().strftime("%Y-%m-%d")
                if USE_POSTGRES:
                    cur.execute("""UPDATE ordenes SET maquilero=%s,fecha_salida_maquila=%s,fecha_entrega_maquila=%s,
                        piezas_enviadas=%s,piezas_entregadas=%s,tela_reposicion_kg_salida=%s,
                        maquila_usuario=%s,maquila_obs=%s,estado_actual=%s,ubicacion=%s WHERE id=%s""",
                        (maq,f_sal,f_ent or None,p_env,p_ent,kg_sal,user,obs,estado,ubi,orden_id))
                else:
                    cur.execute("""UPDATE ordenes SET maquilero=?,fecha_salida_maquila=?,fecha_entrega_maquila=?,
                        piezas_enviadas=?,piezas_entregadas=?,tela_reposicion_kg_salida=?,
                        maquila_usuario=?,maquila_obs=?,estado_actual=?,ubicacion=? WHERE id=?""",
                        (maq,f_sal,f_ent or None,p_env,p_ent,kg_sal,user,obs,estado,ubi,orden_id))
            else:
                # Entrega: sumar | reemplazar | limpiar
                modo = (request.form.get("modo_entrega") or "reemplazar").strip()
                prev = 0
                try:
                    prev = int(o.get("piezas_entregadas") or 0)
                except Exception:
                    prev = 0
                if modo == "limpiar":
                    total_ent = 0
                    f_ent = None
                    estado = "Enviado_Maquila"
                    ubi = "Maquila"
                elif modo == "sumar":
                    total_ent = prev + p_ent
                else:
                    total_ent = p_ent
                if modo != "limpiar":
                    p_env_ref = p_env or int(o.get("piezas_enviadas") or o.get("piezas_cortadas") or 0)
                    if total_ent <= 0:
                        estado = "Enviado_Maquila"
                        ubi = "Maquila"
                        f_ent = f_ent or None
                    elif p_env_ref > 0 and total_ent >= p_env_ref:
                        estado = "Terminado"
                        ubi = "Maquila"
                    else:
                        estado = "Entregado_Parcial"
                        ubi = "Maquila"
                p_ent = total_ent
                if not f_sal:
                    f_sal = o.get("fecha_salida_maquila") or ""
                if not maq:
                    maq = o.get("maquilero") or ""
                # si no mandaron kg_sal en form de entrega, conservar el de la orden
                if request.form.get("tela_reposicion_kg_salida") in (None, ""):
                    try:
                        kg_sal = float(o.get("tela_reposicion_kg_salida") or 0)
                    except Exception:
                        kg_sal = 0.0
                if USE_POSTGRES:
                    cur.execute("""UPDATE ordenes SET maquilero=%s,fecha_salida_maquila=%s,fecha_entrega_maquila=%s,
                        piezas_enviadas=%s,piezas_entregadas=%s,tela_reposicion_kg_salida=%s,tela_reposicion_kg_regreso=%s,
                        maquila_usuario=%s,maquila_obs=%s,estado_actual=%s,ubicacion=%s WHERE id=%s""",
                        (maq,f_sal or None,f_ent or None,p_env,p_ent,kg_sal,kg_reg,user,obs,estado,ubi,orden_id))
                else:
                    cur.execute("""UPDATE ordenes SET maquilero=?,fecha_salida_maquila=?,fecha_entrega_maquila=?,
                        piezas_enviadas=?,piezas_entregadas=?,tela_reposicion_kg_salida=?,tela_reposicion_kg_regreso=?,
                        maquila_usuario=?,maquila_obs=?,estado_actual=?,ubicacion=? WHERE id=?""",
                        (maq,f_sal or None,f_ent or None,p_env,p_ent,kg_sal,kg_reg,user,obs,estado,ubi,orden_id))


            # Auto +45 dias para Programa SOLO si no hay fecha programada (editable despues)
            if (o.get("tipo") or "").strip().lower() == "programa" and f_sal:
                if not (o.get("fecha_entrega_programada") or "").strip():
                    f_auto = fecha_entrega_auto_programa(f_sal)
                    if f_auto:
                        if USE_POSTGRES:
                            cur.execute("UPDATE ordenes SET fecha_entrega_programada=%s WHERE id=%s", (f_auto, orden_id))
                        else:
                            cur.execute("UPDATE ordenes SET fecha_entrega_programada=? WHERE id=?", (f_auto, orden_id))

        elif accion == "programar_entrega":
            # Actualiza fecha prometida de entrega del maquilero; si cambia, cuenta reagendado
            f_prog = request.form.get("fecha_entrega_programada", "").strip()
            obs_r = request.form.get("reagenda_obs", "").strip()
            # ensure cols
            try:
                if USE_POSTGRES:
                    for sql in [
                        "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS fecha_entrega_programada TEXT",
                        "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS reagendados INT DEFAULT 0",
                        "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS historial_reagenda TEXT DEFAULT '[]'",
                    ]:
                        try: cur.execute(sql)
                        except Exception: pass
                else:
                    for col, defv in [("fecha_entrega_programada", "TEXT"), ("reagendados", "INTEGER DEFAULT 0"), ("historial_reagenda", "TEXT DEFAULT '[]'")]:
                        try: cur.execute("ALTER TABLE ordenes ADD COLUMN " + col + " " + defv)
                        except Exception: pass
            except Exception as e:
                print("cols entrega prog", e)
            prev = (o.get("fecha_entrega_programada") or "").strip()
            reag = int(o.get("reagendados") or 0)
            hist = []
            try:
                hist = json.loads(o.get("historial_reagenda") or "[]")
                if not isinstance(hist, list):
                    hist = []
            except Exception:
                hist = []
            if prev and f_prog and prev != f_prog:
                reag += 1
                hist.append({
                    "de": prev,
                    "a": f_prog,
                    "fecha": now_mx().strftime("%Y-%m-%d %H:%M"),
                    "usuario": user,
                    "obs": obs_r,
                })
            elif not prev and f_prog:
                hist.append({
                    "de": None,
                    "a": f_prog,
                    "fecha": now_mx().strftime("%Y-%m-%d %H:%M"),
                    "usuario": user,
                    "obs": obs_r or "Programacion inicial",
                })
            hj = json.dumps(hist, ensure_ascii=False)
            if USE_POSTGRES:
                cur.execute("""UPDATE ordenes SET fecha_entrega_programada=%s, reagendados=%s, historial_reagenda=%s WHERE id=%s""",
                            (f_prog or None, reag, hj, orden_id))
            else:
                cur.execute("""UPDATE ordenes SET fecha_entrega_programada=?, reagendados=?, historial_reagenda=? WHERE id=?""",
                            (f_prog or None, reag, hj, orden_id))


        elif accion == "tendido":
            p1 = request.form.get("persona1","").strip()
            p2 = request.form.get("persona2","").strip()
            fi = request.form.get("fecha_inicio","").strip()
            hi = request.form.get("hora_inicio","").strip()
            ff = request.form.get("fecha_fin","").strip() or None
            hf = request.form.get("hora_fin","").strip() or None
            obs = request.form.get("tendido_obs","").strip()
            tid = (request.form.get("tendido_id") or "").strip()
            telas = request.form.getlist("bloque_tela[]")
            colores = request.form.getlist("bloque_color[]")
            lienzos = request.form.getlist("bloque_lienzos[]")
            largos = request.form.getlist("bloque_largo[]")
            anchos = request.form.getlist("bloque_ancho[]")
            bloques = []
            for i in range(len(telas)):
                if not (telas[i] or "").strip():
                    continue
                bloques.append({
                    "tela": telas[i].strip(),
                    "color": (colores[i] if i < len(colores) else "").strip(),
                    "lienzos": (lienzos[i] if i < len(lienzos) else "").strip(),
                    "largo": (largos[i] if i < len(largos) else "").strip(),
                    "ancho": (anchos[i] if i < len(anchos) else "").strip(),
                })
            bj = json.dumps(bloques, ensure_ascii=False)
            # Asegurar tabla y columna en la BD (por si el deploy anterior no las creo)
            try:
                if USE_POSTGRES:
                    cur.execute("""CREATE TABLE IF NOT EXISTS tendidos (
                        id SERIAL PRIMARY KEY, orden_id INT, persona1 TEXT, persona2 TEXT,
                        fecha_inicio TEXT, hora_inicio TEXT, fecha_fin TEXT, hora_fin TEXT,
                        bloques_base INT DEFAULT 0, bloques_entretela INT DEFAULT 0, bloques_combinacion INT DEFAULT 0,
                        observaciones TEXT, registrado_por TEXT, bloques_json TEXT DEFAULT '[]',
                        fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
                    cur.execute("ALTER TABLE tendidos ADD COLUMN IF NOT EXISTS bloques_json TEXT DEFAULT '[]'")
                else:
                    cur.execute("""CREATE TABLE IF NOT EXISTS tendidos (
                        id INTEGER PRIMARY KEY AUTOINCREMENT, orden_id INTEGER, persona1 TEXT, persona2 TEXT,
                        fecha_inicio TEXT, hora_inicio TEXT, fecha_fin TEXT, hora_fin TEXT,
                        bloques_base INTEGER DEFAULT 0, bloques_entretela INTEGER DEFAULT 0, bloques_combinacion INTEGER DEFAULT 0,
                        observaciones TEXT, registrado_por TEXT, bloques_json TEXT DEFAULT '[]',
                        fecha_registro TEXT DEFAULT CURRENT_TIMESTAMP)""")
                    try:
                        cur.execute("ALTER TABLE tendidos ADD COLUMN bloques_json TEXT DEFAULT '[]'")
                    except Exception:
                        pass
            except Exception as e:
                print("ensure tendidos:", e)
            completo = bool(ff and hf)
            if USE_POSTGRES:
                if tid and str(tid).isdigit():
                    cur.execute("""UPDATE tendidos SET persona1=%s, persona2=%s, fecha_inicio=%s, hora_inicio=%s,
                        fecha_fin=%s, hora_fin=%s, observaciones=%s, bloques_json=%s
                        WHERE id=%s AND orden_id=%s""",
                        (p1, p2, fi, hi, ff, hf, obs, bj, int(tid), orden_id))
                else:
                    cur.execute("""INSERT INTO tendidos
                        (orden_id, persona1, persona2, fecha_inicio, hora_inicio, fecha_fin, hora_fin,
                         observaciones, registrado_por, bloques_json)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (orden_id, p1, p2, fi, hi, ff, hf, obs, user, bj))
            else:
                if tid and str(tid).isdigit():
                    cur.execute("""UPDATE tendidos SET persona1=?, persona2=?, fecha_inicio=?, hora_inicio=?,
                        fecha_fin=?, hora_fin=?, observaciones=?, bloques_json=?
                        WHERE id=? AND orden_id=?""",
                        (p1, p2, fi, hi, ff, hf, obs, bj, int(tid), orden_id))
                else:
                    cur.execute("""INSERT INTO tendidos
                        (orden_id, persona1, persona2, fecha_inicio, hora_inicio, fecha_fin, hora_fin,
                         observaciones, registrado_por, bloques_json)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (orden_id, p1, p2, fi, hi, ff, hf, obs, user, bj))
            if not completo:
                if USE_POSTGRES:
                    cur.execute("UPDATE ordenes SET estado_actual='En_Tendido' WHERE id=%s", (orden_id,))
                else:
                    cur.execute("UPDATE ordenes SET estado_actual='En_Tendido' WHERE id=?", (orden_id,))

        elif accion == "listo_taller":
            if USE_POSTGRES:
                cur.execute("UPDATE ordenes SET estado_actual='Listo_Taller',ubicacion='Taller' WHERE id=%s", (orden_id,))
            else:
                cur.execute("UPDATE ordenes SET estado_actual='Listo_Taller',ubicacion='Taller' WHERE id=?", (orden_id,))
        conn.commit(); conn.close()
        # Alerta campanita
        try:
            msgs = {
                "numero": "Se modifico el numero de orden",
                "corte": "Se actualizaron datos de corte",
                "habilitado": "Se actualizo habilitado",
                "maquila": "Se actualizo maquila / envio / entrega",
                "listo_taller": "Orden marcada lista en taller",
                "tendido": "Se guardo o edito un tendido",
            }
            msg = msgs.get(accion, "Se modifico la orden")
            if accion == "programar_entrega":
                msg = "Fecha entrega maquilero actualizada"
                if request.form.get("fecha_entrega_programada"):
                    msg += ": " + request.form.get("fecha_entrega_programada")
            elif accion == "maquila" and request.form.get("marcar_enviado") == "1":
                msg = "Orden ENVIADA a maquila"
            elif accion == "maquila" and request.form.get("guardar_programacion") == "1":
                msg = "Programacion de envio a maquila guardada (sigue en taller)"
            crear_notificacion(orden_id, o.get("numero_orden"), msg)
        except Exception as e:
            print("notif:", e)
        return redirect(url_for("ver_orden", orden_id=orden_id))

    



    # --- Tendido HTML ---
    tendido_rows = ""
    for t in (tendidos or []):
        mins = minutos_tendido(t.get("fecha_inicio"), t.get("hora_inicio"), t.get("fecha_fin"), t.get("hora_fin"))
        pareja = (t.get("persona1") or "-") + " + " + (t.get("persona2") or "-")
        try:
            bl = json.loads(t.get("bloques_json") or "[]")
        except Exception:
            bl = []
        bl_txt = ""
        if bl:
            bl_txt = "<ul style='margin:0;padding-left:1.1rem;font-size:.8rem'>"
            sum_m = 0.0
            for b in bl:
                m = metros_bloque(b)
                sum_m += m
                bl_txt += "<li><strong>" + str(b.get("tela") or "") + "</strong> / " + str(b.get("color") or "")
                bl_txt += " · " + str(b.get("lienzos") or "") + " lienzos · largo " + str(b.get("largo") or "")
                bl_txt += " · ancho " + str(b.get("ancho") or "—")
                bl_txt += " → <strong>" + ("%.1f" % m) + " m</strong></li>"
            bl_txt += "</ul><div style='font-size:.8rem;margin-top:.2rem'>Total: <strong>" + ("%.1f" % sum_m) + " m</strong></div>"
        else:
            bl_txt = "<span style='color:#94a3b8'>—</span>"
        pendiente = not (t.get("fecha_fin") and t.get("hora_fin"))
        est_t = '<span class="badge badge-pend">En proceso</span>' if pendiente else '<span class="badge badge-ok">Completo</span>'
        edit_btn = ""
        if can_edit():
            # data for edit via query params on same form - use link with id
            edit_btn = '<a class="btn btn-outline btn-sm" href="?editar_tendido=' + str(t.get("id")) + '#tendido">Editar</a>'
        tendido_rows += (
            "<tr><td>" + pareja + "</td>"
            "<td>" + str(t.get("fecha_inicio") or "") + " " + str(t.get("hora_inicio") or "") + "</td>"
            "<td>" + (str(t.get("fecha_fin") or "") + " " + str(t.get("hora_fin") or "") if not pendiente else "<em>Pendiente</em>") + "</td>"
            "<td><strong>" + (str(mins) + " min" if mins is not None else "-") + "</strong></td>"
            "<td>" + bl_txt + "</td><td>" + est_t + "</td>"
            "<td>" + str(t.get("observaciones") or "") + " " + edit_btn + "</td></tr>"
        )
    tendido_table = (
        ('<table><thead><tr><th>Pareja</th><th>Inicio</th><th>Fin</th><th>Duracion</th><th>Bloques</th><th>Estado</th><th></th></tr></thead><tbody>'
         + tendido_rows + "</tbody></table>") if tendido_rows else '<p style="color:#94a3b8">Sin tendidos registrados.</p>'
    )
    # form values if editing
    edit_id = (request.args.get("editar_tendido") or "").strip()
    et = None
    for t in (tendidos or []):
        if str(t.get("id")) == str(edit_id):
            et = t
            break
    try:
        edit_bloques = json.loads(et.get("bloques_json") or "[]") if et else []
    except Exception:
        edit_bloques = []
    form_tendido = ""
    if can_edit():
        v_p1 = (et.get("persona1") if et else "") or ""
        v_p2 = (et.get("persona2") if et else "") or ""
        v_fi = (et.get("fecha_inicio") if et else "") or ""
        v_hi = (et.get("hora_inicio") if et else "") or ""
        v_ff = (et.get("fecha_fin") if et else "") or ""
        v_hf = (et.get("hora_fin") if et else "") or ""
        v_obs = (et.get("observaciones") if et else "") or ""
        v_tid = str(et.get("id")) if et else ""
        titulo_form = "Editar tendido #" + v_tid if et else "Registrar tendido (se puede guardar sin hora de fin)"
        # prefill blocks JS
        prefill = ""
        if edit_bloques:
            for b in edit_bloques:
                prefill += "addBloqueTendido(%s,%s,%s,%s,%s);" % (
                    json.dumps(b.get("tela") or ""),
                    json.dumps(b.get("color") or ""),
                    json.dumps(str(b.get("lienzos") or "")),
                    json.dumps(str(b.get("largo") or "")),
                    json.dumps(str(b.get("ancho") or "")),
                )
        else:
            prefill = "addBloqueTendido('','','','','');"
        form_tendido = (
            '<details style="margin-top:.6rem" open id="tendido"><summary style="cursor:pointer;font-weight:600">' + titulo_form + '</summary>'
            '<form method="POST" style="margin-top:.55rem" id="formTendido"><input type="hidden" name="accion" value="tendido">'
            '<input type="hidden" name="tendido_id" value="' + v_tid + '">'
            '<div class="form-row">'
            '<div><label>Persona 1 *</label><input name="persona1" required value="' + v_p1 + '" placeholder="Nombre"></div>'
            '<div><label>Persona 2 *</label><input name="persona2" required value="' + v_p2 + '" placeholder="Nombre"></div></div>'
            '<div class="form-row">'
            '<div><label>Fecha inicio *</label><input type="date" name="fecha_inicio" required value="' + v_fi + '"></div>'
            '<div><label>Hora inicio *</label><input type="time" name="hora_inicio" required value="' + v_hi + '"></div>'
            '<div><label>Fecha fin (opcional)</label><input type="date" name="fecha_fin" value="' + v_ff + '"></div>'
            '<div><label>Hora fin (opcional)</label><input type="time" name="hora_fin" value="' + v_hf + '"></div></div>'
            '<p style="font-size:.8rem;color:#64748b;margin-bottom:.5rem">Si no pones fin, la orden queda en estado <strong>En tendido</strong> y puedes seguir agregando bloques.</p>'
            '<h3 style="font-size:.95rem;margin:0.5rem 0 0.4rem">Bloques</h3>'
            '<div id="bloquesTendido"></div>'
            '<button type="button" class="btn btn-outline btn-sm" onclick="addBloqueTendido(\'\',\'\',\'\',\'\',\'\')" style="margin-bottom:.7rem">+ Agregar bloque</button>'
            '<label>Observaciones</label><textarea name="tendido_obs" rows="2">' + v_obs + '</textarea>'
            '<button type="submit" class="btn btn-primary btn-sm">Guardar tendido</button>'
            + (' <a href="/orden/' + str(orden_id) + '" class="btn btn-outline btn-sm">Cancelar edicion</a>' if et else '')
            + '</form></details>'
            '<script>'
            'function addBloqueTendido(tela,color,lienzos,largo,ancho){'
            'var c=document.getElementById("bloquesTendido");'
            'var d=document.createElement("div");'
            'd.className="card"; d.style="padding:.7rem;background:#f8fafc;margin-bottom:.45rem";'
            'tela=tela||"";color=color||"";lienzos=lienzos||"";largo=largo||"";ancho=ancho||"";'
            'd.innerHTML=`<div class="form-row">'
            + '<div><label>Tela</label><input name="bloque_tela[]" value="${tela}" placeholder="Base, Entretela, Combinacion"></div>'
            + '<div><label>Color</label><input name="bloque_color[]" value="${color}"></div>'
            + '<div><label>Cantidad de lienzos</label><input type="number" name="bloque_lienzos[]" min="0" value="${lienzos}"></div>'
            + '<div><label>Largo del bloque</label><input name="bloque_largo[]" value="${largo}" placeholder="Ej. 2.5 m"></div>'
            + '<div><label>Ancho de tela</label><input name="bloque_ancho[]" value="${ancho}" placeholder="Ej. 1.50 m"></div>'
            + '</div><button type="button" class="btn btn-outline btn-sm" onclick="this.parentNode.remove()">Quitar</button>`;'
            'c.appendChild(d);}'
            + prefill +
            '</script>'
        )
    seccion_tendido = (
        '<div class="card"><h2>1b. Tendido (antes de cortar)</h2>'
        '<p style="color:#64748b;font-size:.85rem;margin-bottom:.5rem">Puedes guardar incompleto (sin hora fin). Varios registros por orden. Editable.</p>'
        + tendido_table + form_tendido + "</div>"
    )

    try: tallas = json.loads(o.get("tallas_json") or "{}")
    except: tallas = {}
    th = " ".join(f'<span class="badge badge-info">{k}:{v}</span>' for k,v in tallas.items())
    dif = (o.get("piezas_cortadas") or 0) - (o.get("piezas_programadas") or 0)
    dif_txt = " · <span style='color:#059669'>OK</span>" if dif >= 0 else f" · <span style='color:#dc2626'>Faltan {abs(dif)}</span>"

    cerrada = orden_cerrada_por_aduana(o)
    # Precio maquila e importe (sobre piezas entregadas; si 0 usa enviadas/cortadas)
    precio_u = get_precio_modelo(o.get("modelo"), o.get("color"))
    pzas_calc = int(o.get("piezas_entregadas") or 0)
    if pzas_calc <= 0:
        pzas_calc = int(o.get("piezas_enviadas") or o.get("piezas_cortadas") or 0)
    imp = calc_importe_maquila(precio_u, pzas_calc)
    bultos_n = int(o.get("bultos") or 0)
    if is_admin_or_gerente():
        html_importe = (
            '<p>Bultos / bolsas: <strong>%s</strong>'
            ' · Precio maquila (sin IVA): <strong>$%s</strong> / pza'
            ' · Base calculo: <strong>%s</strong> pzas (entregadas/enviadas)'
            ' · Subtotal: <strong>$%s</strong>'
            ' · IVA 16%%: <strong>$%s</strong>'
            ' · <span style="color:#059669">Pago maquilero c/IVA: <strong>$%s</strong></span></p>'
        ) % (
            bultos_n,
            "{:,.2f}".format(precio_u),
            pzas_calc,
            "{:,.2f}".format(imp["subtotal"]),
            "{:,.2f}".format(imp["iva"]),
            "{:,.2f}".format(imp["total"]),
        )
    else:
        html_importe = '<p>Bultos / bolsas: <strong>%s</strong></p>' % bultos_n


    banner_cierre = ""
    if cerrada:
        banner_cierre = (
            '<div class="alert alert-ok" style="border-left:4px solid #059669">'
            '<strong>✓ Envio a maquila COMPLETADO</strong> — Confirmado por Aduana'
        )
        if o.get("aduana_fecha_entrega"):
            banner_cierre += " el <strong>" + str(o.get("aduana_fecha_entrega")) + "</strong>"
        if o.get("aduana_usuario"):
            banner_cierre += " · " + str(o.get("aduana_usuario"))
        if not is_admin_or_gerente():
            banner_cierre += '<br><span style="font-size:.85rem">Orden cerrada: no se puede editar (solo Gerente o Admin).</span>'
        else:
            banner_cierre += '<br><span style="font-size:.85rem">Puedes editar porque eres Admin/Gerente.</span>'
        banner_cierre += "</div>"

    # Edicion modelo/color solo admin-gerente
    if is_admin_or_gerente():
        tipo_sel = (o.get("tipo") or "Programa")
        opt_tipo = (
            '<option value="Programa"%s>Programa</option>'
            '<option value="Especial"%s>Especial</option>'
        ) % (
            " selected" if "especial" not in tipo_sel.lower() else "",
            " selected" if "especial" in tipo_sel.lower() else "",
        )
        html_edit_orden = (
            '<p style="margin-top:.5rem"><strong>' + str(o.get("modelo") or "—") + '</strong> / '
            + str(o.get("color") or "—") + " " + th + '</p>'
            '<details style="margin-top:.6rem" open><summary style="cursor:pointer;font-weight:600">'
            '✏️ Modificar datos de la orden (Admin / Gerente)</summary>'
            '<form method="POST" style="margin-top:.5rem">'
            '<input type="hidden" name="accion" value="datos_orden">'
            '<div class="form-row">'
            '<div><label>Modelo</label><input name="modelo" value="' + str(o.get("modelo") or "") + '" required></div>'
            '<div><label>Color</label><input name="color" value="' + str(o.get("color") or "") + '"></div>'
            '<div><label>Tipo</label><select name="tipo">' + opt_tipo + '</select></div>'
            '</div>'
            '<button type="submit" class="btn btn-primary btn-sm">Guardar modelo / color / tipo</button>'
            '</form>'
            '<form method="POST" style="margin-top:.7rem;max-width:320px">'
            '<input type="hidden" name="accion" value="numero">'
            '<label>Número de orden</label>'
            '<input name="numero_orden" required value="' + str(o.get("numero_orden") or "") + '">'
            '<button type="submit" class="btn btn-outline btn-sm">Guardar número</button>'
            '</form></details>'
        )
    else:
        html_edit_orden = (
            '<p style="margin-top:.5rem">' + str(o.get("modelo") or "—") + " / "
            + str(o.get("color") or "—") + " " + th + '</p>'
        )


    
    html_eliminar = ""
    if session.get("area")=="Admin" or session.get("usuario")=="admin":
        html_eliminar = (
            '<form method="POST" action="/orden/eliminar/' + str(o["id"]) + '" '
            'onsubmit="return confirm(\'Eliminar esta orden?\')">'
            '<button type="submit" class="btn btn-danger btn-sm">Eliminar</button></form>'
        )

    body = f'''{banner_cierre}<div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.55rem">
            <div><h1 style="margin-bottom:.2rem">Orden: {o["numero_orden"]}</h1>
            <span class="badge badge-info">{o["estado_actual"]}</span>
            <span class="badge badge-warn">{o.get("tipo") or ""}</span></div>
            <div style="display:flex;gap:.4rem;flex-wrap:wrap">
            <a href="/ordenes" class="btn btn-outline">← Órdenes</a>
            {html_eliminar}
            </div>
        </div>
        {html_edit_orden}
    </div>
    <div class="grid2">
    <div class="card"><h2>1. Corte</h2>
        <p>Programadas: <strong>{o.get("piezas_programadas") or 0}</strong> ·
           Cortadas: <strong>{o.get("piezas_cortadas") or 0}</strong>{dif_txt}</p>
        <p>Inicio: {o.get("fecha_inicio_corte") or "—"} · Fin: {o.get("fecha_final_corte") or "—"}</p>
        <p>Tampografía: {o.get("tampografia_lista") or "No"} ({o.get("fecha_tampografia") or "—"})</p>
        <details style="margin-top:.55rem"><summary style="cursor:pointer;font-weight:600">Editar Corte</summary>
        <form method="POST" style="margin-top:.55rem"><input type="hidden" name="accion" value="corte">
            <div class="form-row">
                <div><label>Programadas</label><input type="number" name="piezas_programadas" value="{o.get("piezas_programadas") or 0}"></div>
                <div><label>Cortadas</label><input type="number" name="piezas_cortadas" value="{o.get("piezas_cortadas") or 0}"></div>
                <div><label>Bultos / bolsas</label><input type="number" name="bultos" value="{o.get("bultos") or 0}" min="0" title="Bolsas que salen a maquilero"></div>
            </div>
            <div class="form-row">
                <div><label>Inicio</label><input type="date" name="fecha_inicio_corte" value="{o.get("fecha_inicio_corte") or ""}"></div>
                <div><label>Final</label><input type="date" name="fecha_final_corte" value="{o.get("fecha_final_corte") or ""}"></div>
                <div><label>Tampografía</label><input type="date" name="fecha_tampografia" value="{o.get("fecha_tampografia") or ""}"></div>
            </div>
            <label>¿Tampografía lista?</label>
            <select name="tampografia_lista">
                <option value="No" {"selected" if o.get("tampografia_lista")=="No" else ""}>No</option>
                <option value="Si" {"selected" if o.get("tampografia_lista")=="Si" else ""}>Sí</option>
            </select>
            <button type="submit" class="btn btn-primary btn-sm">Guardar</button>
        </form></details>
    </div>
    ''' + seccion_tendido + f'''<div class="card"><h2>2. Habilitado</h2>
        <p>Estado: <strong>{o.get("habilitado_estado") or "Pendiente"}</strong></p>
        <p>{o.get("habilitado_usuario") or ""} {o.get("habilitado_obs") or ""}</p>
        <details style="margin-top:.55rem"><summary style="cursor:pointer;font-weight:600">Registrar / Editar</summary>
        <form method="POST" style="margin-top:.55rem"><input type="hidden" name="accion" value="habilitado">
            <label>Estado</label>
            <select name="habilitado_estado"><option value="Completo">Completo</option><option value="Parcial" selected>Parcial</option></select>
            <label>Observaciones</label><textarea name="habilitado_obs" rows="2">{o.get("habilitado_obs") or ""}</textarea>
            <button type="submit" class="btn btn-primary btn-sm">Guardar</button>
        </form></details>
    </div>
    </div>
    <div class="card"><h2>3. Maquila (envio y entrega)</h2>
        <p>{badge_ubicacion(o.get("ubicacion"))} {badge_estado(o.get("estado_actual"))}</p>
        <p>Maquilero: <strong>{o.get("maquilero") or "—"}</strong></p>
        <p>Salida: {o.get("fecha_salida_maquila") or "—"} · Piezas enviadas: <strong>{o.get("piezas_enviadas") or 0}</strong></p>
        {html_importe}
        <p>Entrega programada: <strong>{o.get("fecha_entrega_programada") or "—"}</strong>
        {" · Reagendados: <strong>"+str(o.get("reagendados") or 0)+"</strong>" if int(o.get("reagendados") or 0)>0 else ""}</p>
        <p>Entrega real: {o.get("fecha_entrega_maquila") or "—"} · Piezas entregadas: <strong>{o.get("piezas_entregadas") or 0}</strong></p>
        {('<div class="alert alert-ok">Proceso terminado: maquilero entrego todo</div>' if o.get("estado_actual")=="Terminado" else "")}
        {('<div class="alert alert-err">Entrega parcial: faltan piezas</div>' if o.get("estado_actual")=="Entregado_Parcial" else "")}
        <p style="font-size:.85rem;color:#64748b;margin:.4rem 0">Ubicacion actual: <strong>{"En taller de corte" if (o.get("ubicacion") or "Taller")=="Taller" else "En maquila"}</strong>
        {" · Programado: " + str(o.get("maquilero") or "") + " / " + str(o.get("fecha_salida_maquila") or "") if o.get("maquilero") or o.get("fecha_salida_maquila") else ""}</p>
        <details style="margin-top:.55rem" open><summary style="cursor:pointer;font-weight:600">Gestionar maquila / envio</summary>
        <form method="POST" style="margin-top:.55rem"><input type="hidden" name="accion" value="maquila">
            <p style="font-size:.82rem;color:#64748b;margin-bottom:.5rem"><strong>1. Programar</strong> (guarda maquilero y fecha sin sacar del taller)
            · Tela reposicion salida: <strong>{o.get("tela_reposicion_kg_salida") or 0}</strong> kg
            · Regreso: <strong>{o.get("tela_reposicion_kg_regreso") or 0}</strong> kg</p>
            <div class="form-row">
                <div><label>Maquilero</label><input name="maquilero" value="{o.get("maquilero") or ""}" placeholder="Nombre del maquilero"></div>
                <div><label>Fecha de salida prevista</label><input type="date" name="fecha_salida_maquila" value="{o.get("fecha_salida_maquila") or ""}"></div>
                <div><label>Piezas a enviar</label><input type="number" name="piezas_enviadas" value="{o.get("piezas_enviadas") or o.get("piezas_cortadas") or 0}"></div>
                <div><label>Tela de reposicion (kg se lleva)</label>
                    <input type="number" step="0.01" min="0" name="tela_reposicion_kg_salida"
                        value="{o.get("tela_reposicion_kg_salida") or 0}" placeholder="Kg"></div>
            </div>
            <label>Observaciones</label><textarea name="maquila_obs" rows="2">{o.get("maquila_obs") or ""}</textarea>
            <button type="submit" name="guardar_programacion" value="1" class="btn btn-primary btn-sm" style="margin-bottom:.8rem">Guardar programacion (sigue en taller)</button>
            <hr style="border:none;border-top:1px solid #e2e8f0;margin:.8rem 0">
            <p style="font-size:.82rem;color:#64748b;margin-bottom:.5rem"><strong>2. Enviar a maquila</strong> (cambia ubicacion a maquila)</p>
            <button type="submit" name="marcar_enviado" value="1" class="btn btn-warning btn-sm"
                onclick="return confirm('¿Confirmar que YA SALIO a maquila?')">Marcar como ENVIADO a maquila</button>
            <hr style="border:none;border-top:1px solid #e2e8f0;margin:.8rem 0">
            <p style="font-size:.82rem;color:#64748b;margin-bottom:.5rem"><strong>3. Entrega del maquilero</strong>
            — Ya registradas: <strong>{o.get("piezas_entregadas") or 0}</strong> pzas
            · Fecha real: <strong>{o.get("fecha_entrega_maquila") or "—"}</strong></p>
            <div class="form-row">
                <div><label>Fecha entrega real</label><input type="date" name="fecha_entrega_maquila" value="{o.get("fecha_entrega_maquila") or ""}"></div>
                <div><label>Piezas (total o a sumar)</label><input type="number" name="piezas_entregadas" value="{o.get("piezas_entregadas") or 0}" min="0"></div>
                <div><label>Tela de reposicion (kg regresa)</label>
                    <input type="number" step="0.01" min="0" name="tela_reposicion_kg_regreso"
                        value="{o.get("tela_reposicion_kg_regreso") or 0}" placeholder="Kg"></div>
            </div>
            <p style="font-size:.78rem;color:#64748b;margin:.25rem 0 .5rem">
                Kg se llevo: <strong>{o.get("tela_reposicion_kg_salida") or 0}</strong>
                · Kg regresa: <strong>{o.get("tela_reposicion_kg_regreso") or 0}</strong>
                · Diferencia: <strong>{round(float(o.get("tela_reposicion_kg_salida") or 0) - float(o.get("tela_reposicion_kg_regreso") or 0), 2)}</strong> kg
            </p>
            <div class="form-row">
                <div><label>Modo</label>
                <select name="modo_entrega">
                    <option value="reemplazar" selected>Corregir / fijar total (recomendado si hubo error o duplicado)</option>
                    <option value="sumar">Sumar a lo ya entregado (entrega parcial nueva)</option>
                    <option value="limpiar">Limpiar entrega (poner 0 y quitar fecha)</option>
                </select></div>
            </div>
            <button type="submit" class="btn btn-success btn-sm">Guardar entrega</button>
            <p style="font-size:.75rem;color:#94a3b8;margin-top:.35rem">Si duplicaste piezas, elige <em>Corregir / fijar total</em> y escribe el numero correcto.</p>
        </form></details>
        <details style="margin-top:.55rem" open><summary style="cursor:pointer;font-weight:600">Fecha de entrega programada (agenda maquilero)</summary>
        <form method="POST" style="margin-top:.55rem"><input type="hidden" name="accion" value="programar_entrega">
            <p style="font-size:.82rem;color:#64748b;margin-bottom:.5rem">
                {"<strong>Programa:</strong> se llena sola con salida + 45 dias la primera vez. Puedes modificarla para reagendar o medir incumplimiento. " if (o.get("tipo") or "").lower() == "programa" else "Coloca la fecha de entrega programada. "}
                Si la cambias, se cuenta como <strong>reagendado</strong>.</p>
            <div class="form-row">
                <div><label>Fecha entrega programada</label>
                <input type="date" name="fecha_entrega_programada" value="{o.get("fecha_entrega_programada") or ""}"></div>
                <div><label>Motivo (si reagenda)</label>
                <input name="reagenda_obs" placeholder="Ej. falta tela, atraso, etc."></div>
            </div>
            <button type="submit" class="btn btn-primary btn-sm">Guardar / actualizar fecha entrega</button>
            <p style="font-size:.78rem;color:#64748b;margin-top:.4rem">Reagendados: <strong>{o.get("reagendados") or 0}</strong></p>
        </form></details>
        <details style="margin-top:.55rem"><summary style="cursor:pointer;font-weight:600">Bultos (ajuste Aduana)</summary>
        <form method="POST" style="margin-top:.55rem"><input type="hidden" name="accion" value="bultos_aduana">
            <p style="font-size:.82rem;color:#64748b">Si no cuadran con lo reportado por corte, Aduana puede corregirlos.</p>
            <div class="form-row">
                <div><label>Bultos / bolsas</label>
                <input type="number" name="bultos" value="{o.get("bultos") or 0}" min="0"></div>
            </div>
            <button type="submit" class="btn btn-primary btn-sm">Actualizar bultos</button>
        </form></details>

        {('<form method="POST" style="margin-top:.5rem"><input type="hidden" name="accion" value="listo_taller"><button type="submit" class="btn btn-outline btn-sm">Marcar listo en taller</button></form>' if (o.get("ubicacion") or "Taller")=="Taller" and o.get("estado_actual") not in ("Terminado","Enviado_Maquila") else "")}
    </div>'''

    if cerrada and not is_admin_or_gerente():
        body = body.replace('<form method="POST"', '<div class="locked-form" style="opacity:.9;pointer-events:none"')
        body = body.replace('</form>', '<p style="font-size:.75rem;color:#94a3b8;margin-top:.3rem">Edicion bloqueada (orden cerrada por Aduana)</p></div>')
        body = body.replace('type="submit"', 'type="button" disabled')
    return page(f"Orden {o['numero_orden']}", body, session)




@app.route("/orden/eliminar/<int:orden_id>", methods=["POST"])
@login_required
@edit_required
def eliminar_orden(orden_id):
    # Solo admin puede eliminar
    if session.get("area") != "Admin" and session.get("usuario") != "admin":
        return page("No autorizado", '<div class="alert alert-err">Solo el administrador puede eliminar órdenes.</div><a href="/ordenes" class="btn btn-outline">Volver</a>', session)
    conn = get_db(); cur = conn.cursor()
    try:
        # Liberar punto si estaba ligado
        if USE_POSTGRES:
            cur.execute("UPDATE puntos SET orden_id=NULL, estado='Trazo Listo' WHERE orden_id=%s", (orden_id,))
            cur.execute("DELETE FROM ordenes WHERE id=%s", (orden_id,))
        else:
            cur.execute("UPDATE puntos SET orden_id=NULL, estado='Trazo Listo' WHERE orden_id=?", (orden_id,))
            cur.execute("DELETE FROM ordenes WHERE id=?", (orden_id,))
        conn.commit()
    except Exception as e:
        conn.rollback()
        conn.close()
        return page("Error", f'<div class="alert alert-err">{e}</div>', session)
    conn.close()
    return redirect(url_for("lista_ordenes"))



@app.route("/precios", methods=["GET", "POST"])
@login_required
@admin_gerente_required
def precios_maquila():
    """Catalogo de precios por modelo + color (sin IVA). Solo admin/gerente."""
    conn = get_db(); cur = dcur(conn)
    ensure_precios_table(cur, conn)
    msg = ""
    if request.method == "POST" and is_admin_or_gerente():
        accion = request.form.get("accion") or "guardar"
        user = session.get("nombre") or session.get("usuario")
        ahora = now_mx().strftime("%Y-%m-%d %H:%M")
        modelo = request.form.get("modelo", "").strip()
        color = request.form.get("color", "").strip()
        if accion == "eliminar":
            pid = (request.form.get("id") or "").strip()
            try:
                if pid:
                    if USE_POSTGRES:
                        cur.execute("DELETE FROM precios_maquila WHERE id=%s", (int(pid),))
                    else:
                        cur.execute("DELETE FROM precios_maquila WHERE id=?", (int(pid),))
                elif modelo:
                    if USE_POSTGRES:
                        cur.execute(
                            "DELETE FROM precios_maquila WHERE lower(modelo)=lower(%s) AND lower(COALESCE(color,''))=lower(%s)",
                            (modelo, color)
                        )
                    else:
                        cur.execute(
                            "DELETE FROM precios_maquila WHERE lower(modelo)=lower(?) AND lower(COALESCE(color,''))=lower(?)",
                            (modelo, color)
                        )
                conn.commit()
                get_precio_modelo._cache = {}
                msg = "Precio eliminado"
            except Exception as e:
                msg = "Error: " + str(e)
        else:
            try:
                precio = float(request.form.get("precio_sin_iva") or 0)
            except Exception:
                precio = 0.0
            if modelo:
                if USE_POSTGRES:
                    cur.execute(
                        "SELECT id FROM precios_maquila WHERE lower(modelo)=lower(%s) AND lower(COALESCE(color,''))=lower(%s)",
                        (modelo, color)
                    )
                    row = cur.fetchone()
                    if row:
                        rid = row["id"] if isinstance(row, dict) else row[0]
                        cur.execute(
                            "UPDATE precios_maquila SET precio_sin_iva=%s, actualizado=%s, actualizado_por=%s, modelo=%s, color=%s WHERE id=%s",
                            (precio, ahora, user, modelo, color, rid)
                        )
                    else:
                        cur.execute(
                            "INSERT INTO precios_maquila (modelo, color, precio_sin_iva, actualizado, actualizado_por) VALUES (%s,%s,%s,%s,%s)",
                            (modelo, color, precio, ahora, user)
                        )
                else:
                    cur.execute(
                        "SELECT id FROM precios_maquila WHERE lower(modelo)=lower(?) AND lower(COALESCE(color,''))=lower(?)",
                        (modelo, color)
                    )
                    row = cur.fetchone()
                    if row:
                        rid = row["id"] if isinstance(row, dict) else row[0]
                        cur.execute(
                            "UPDATE precios_maquila SET precio_sin_iva=?, actualizado=?, actualizado_por=?, modelo=?, color=? WHERE id=?",
                            (precio, ahora, user, modelo, color, rid)
                        )
                    else:
                        cur.execute(
                            "INSERT INTO precios_maquila (modelo, color, precio_sin_iva, actualizado, actualizado_por) VALUES (?,?,?,?,?)",
                            (modelo, color, precio, ahora, user)
                        )
                conn.commit()
                get_precio_modelo._cache = {}
                msg = "Guardado: %s / %s = $%.2f (sin IVA)" % (modelo, color or "(sin color)", precio)
    try:
        cur.execute("SELECT * FROM precios_maquila ORDER BY modelo, color")
        precios = cur.fetchall() or []
    except Exception:
        cur.execute("SELECT * FROM precios_maquila ORDER BY modelo")
        precios = cur.fetchall() or []
    cur.execute("SELECT DISTINCT modelo FROM ordenes WHERE modelo IS NOT NULL AND modelo != '' ORDER BY modelo")
    modelos_ord = [r["modelo"] if isinstance(r, dict) else r[0] for r in (cur.fetchall() or [])]
    cur.execute("SELECT DISTINCT color FROM ordenes WHERE color IS NOT NULL AND color != '' ORDER BY color")
    colores_ord = [r["color"] if isinstance(r, dict) else r[0] for r in (cur.fetchall() or [])]
    conn.close()

    rows = ""
    for p in precios:
        if isinstance(p, dict):
            pid = p.get("id")
            mod = p.get("modelo") or ""
            col = p.get("color") or ""
            pr = float(p.get("precio_sin_iva") or 0)
            act = p.get("actualizado") or ""
            por = p.get("actualizado_por") or ""
        else:
            pid = p[0]
            mod = p[1] or ""
            if len(p) >= 6:
                col, pr, act, por = p[2] or "", float(p[3] or 0), p[4] or "", p[5] or ""
            else:
                col, pr = "", float(p[2] or 0)
                act = p[3] if len(p) > 3 else ""
                por = p[4] if len(p) > 4 else ""
        ej = calc_importe_maquila(pr, 100)
        rows += ("<tr><td><strong>%s</strong></td><td>%s</td><td>$%.2f</td><td>$%.2f</td><td>$%.2f</td><td>%s</td><td>%s</td>"
                 % (mod, col or "—", pr, ej["subtotal"], ej["total"], act, por))
        if is_admin_or_gerente():
            rows += ('<td><form method="POST" style="display:inline" onsubmit="return confirm(\'Eliminar?\')">'
                     '<input type="hidden" name="accion" value="eliminar">'
                     '<input type="hidden" name="id" value="%s">'
                     '<button type="submit" class="btn btn-danger btn-sm">X</button></form></td>' % pid)
        rows += "</tr>"

    form_html = ""
    if is_admin_or_gerente():
        opts_m = "".join('<option value="%s">%s</option>' % (x, x) for x in modelos_ord)
        opts_c = "".join('<option value="%s">%s</option>' % (x, x) for x in colores_ord)
        form_html = (
            '<div class="card"><h2>Agregar / actualizar precio</h2>'
            '<p style="font-size:.82rem;color:#64748b">Precio por <strong>modelo + color</strong> (sin IVA). '
            'Ejemplo: misma pijama en azul y en negro pueden tener precio distinto.</p>'
            '<form method="POST" class="form-row">'
            '<div><label>Modelo *</label><input name="modelo" list="modelos_list" required>'
            '<datalist id="modelos_list">' + opts_m + '</datalist></div>'
            '<div><label>Color</label><input name="color" list="colores_list" placeholder="Color">'
            '<datalist id="colores_list">' + opts_c + '</datalist></div>'
            '<div><label>Precio unitario sin IVA ($)</label>'
            '<input type="number" step="0.01" min="0" name="precio_sin_iva" required></div>'
            '<div style="align-self:flex-end"><button type="submit" class="btn btn-primary">Guardar</button></div>'
            '</form></div>'
        )
    else:
        form_html = '<div class="alert alert-err">Solo Admin o Gerente pueden modificar precios.</div>'

    body = (
        '<div class="card"><h1>Precios de maquila</h1>'
        '<p style="color:#64748b">Por <strong>modelo y color</strong>.</p>'
        + (('<div class="alert alert-ok">' + msg + '</div>') if msg else '')
        + '</div>' + form_html
        + '<div class="card"><h2>Lista</h2>'
        '<table style="font-size:.85rem"><thead><tr>'
        '<th>Modelo</th><th>Color</th><th>Precio sin IVA</th><th>100 pzas subtotal</th><th>100 pzas c/IVA</th>'
        '<th>Actualizado</th><th>Por</th>' + ('<th></th>' if is_admin_or_gerente() else '') +
        '</tr></thead><tbody>' + (rows or '<tr><td colspan="8">Sin precios</td></tr>') +
        '</tbody></table></div>'
    )
    return page("Precios maquila", body, session)



@app.route("/resumen-tela")
@login_required
@admin_gerente_required
def resumen_tela():
    """Resumen de tela: tipo, color, ancho, metros y orden. Solo Admin/Gerente."""
    q_orden = (request.args.get("orden") or "").strip()
    q_tela = (request.args.get("tela") or "").strip()
    q_color = (request.args.get("color") or "").strip()
    conn = get_db(); cur = dcur(conn)
    try:
        cur.execute(
            "SELECT t.id as tendido_id, t.orden_id, t.bloques_json, t.fecha_inicio, t.persona1, t.persona2, "
            "o.numero_orden, o.modelo, o.color as color_orden "
            "FROM tendidos t LEFT JOIN ordenes o ON o.id = t.orden_id "
            "ORDER BY t.id DESC LIMIT 500"
        )
        rows = cur.fetchall() or []
    except Exception as e:
        conn.close()
        return page("Resumen tela", '<div class="alert alert-err">Error: %s</div>' % e, session)
    conn.close()

    detalle = []
    for t in rows:
        try:
            bl = json.loads(t.get("bloques_json") or "[]")
        except Exception:
            bl = []
        if not isinstance(bl, list):
            continue
        num = str(t.get("numero_orden") or ("#" + str(t.get("orden_id") or "")))
        for b in bl:
            if not isinstance(b, dict):
                continue
            tela = str(b.get("tela") or "").strip()
            color = str(b.get("color") or "").strip()
            ancho = str(b.get("ancho") or "").strip()
            metros = metros_bloque(b)
            if q_orden and q_orden.lower() not in num.lower():
                continue
            if q_tela and q_tela.lower() not in tela.lower():
                continue
            if q_color and q_color.lower() not in color.lower():
                continue
            detalle.append({
                "orden": num,
                "modelo": t.get("modelo") or "—",
                "tela": tela or "—",
                "color": color or "—",
                "ancho": ancho or "—",
                "lienzos": b.get("lienzos") or "",
                "largo": b.get("largo") or "",
                "metros": metros,
                "fecha": (t.get("fecha_inicio") or "")[:10],
                "pareja": ((t.get("persona1") or "") + " / " + (t.get("persona2") or "")).strip(" /"),
                "orden_id": t.get("orden_id"),
            })

    # Agrupar por tela + color + ancho
    grupos = {}
    for d in detalle:
        key = (d["tela"].lower(), d["color"].lower(), d["ancho"].lower())
        g = grupos.setdefault(key, {
            "tela": d["tela"], "color": d["color"], "ancho": d["ancho"],
            "metros": 0.0, "bloques": 0, "ordenes": set(),
        })
        g["metros"] += d["metros"]
        g["bloques"] += 1
        g["ordenes"].add(d["orden"])

    g_rows = ""
    for g in sorted(grupos.values(), key=lambda x: (-x["metros"], x["tela"])):
        g_rows += (
            "<tr><td><strong>%s</strong></td><td>%s</td><td>%s</td>"
            "<td>%s</td><td><strong>%.1f m</strong></td><td>%s</td></tr>"
        ) % (
            g["tela"], g["color"], g["ancho"],
            g["bloques"], g["metros"], ", ".join(sorted(g["ordenes"])),
        )
    if not g_rows:
        g_rows = "<tr><td colspan=6>Sin datos de bloques de tendido</td></tr>"

    d_rows = ""
    for d in detalle:
        d_rows += (
            "<tr><td><a href='/orden/%s'><strong>%s</strong></a></td><td>%s</td>"
            "<td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
            "<td><strong>%.1f m</strong></td><td>%s</td><td>%s</td></tr>"
        ) % (
            d["orden_id"] or "", d["orden"], d["modelo"],
            d["tela"], d["color"], d["ancho"], d["lienzos"], d["largo"],
            d["metros"], d["fecha"], d["pareja"],
        )
    if not d_rows:
        d_rows = "<tr><td colspan=10>Sin registros</td></tr>"

    body = (
        '<div class="card"><h1>Resumen de tela (tendido)</h1>'
        '<p style="color:#64748b;font-size:.85rem">Metros = largo × lienzos. Solo Admin y Gerente.</p>'
        '<form method="GET" class="form-row">'
        '<div><label>Orden</label><input name="orden" value="' + q_orden + '" placeholder="Parcial"></div>'
        '<div><label>Tela</label><input name="tela" value="' + q_tela + '"></div>'
        '<div><label>Color</label><input name="color" value="' + q_color + '"></div>'
        '<div style="align-self:flex-end"><button class="btn btn-primary" type="submit">Filtrar</button> '
        '<a href="/resumen-tela" class="btn btn-outline">Limpiar</a></div></form></div>'
        '<div class="card"><h2>Por tipo de tela + color + ancho</h2>'
        '<table style="font-size:.85rem"><thead><tr>'
        '<th>Tela</th><th>Color</th><th>Ancho</th><th>Bloques</th><th>Metros usados</th><th>Ordenes</th>'
        '</tr></thead><tbody>' + g_rows + '</tbody></table></div>'
        '<div class="card"><h2>Detalle por orden / bloque</h2>'
        '<table style="font-size:.8rem"><thead><tr>'
        '<th>Orden</th><th>Modelo</th><th>Tela</th><th>Color</th><th>Ancho</th>'
        '<th>Lienzos</th><th>Largo</th><th>Metros</th><th>Fecha</th><th>Pareja</th>'
        '</tr></thead><tbody>' + d_rows + '</tbody></table></div>'
    )
    return page("Resumen tela", body, session)


@app.route("/agenda")
@login_required
def agenda():
    """Agenda ligera: 1-2 consultas SQL, sin ALTER por request."""
    vista = (request.args.get("vista") or "entregas").strip()
    if vista not in ("entregas", "salidas", "cumplimiento"):
        vista = "entregas"
    ref_s = (request.args.get("fecha") or now_mx().strftime("%Y-%m-%d")).strip()
    try:
        ref = datetime.strptime(ref_s[:10], "%Y-%m-%d").date()
    except Exception:
        ref = now_mx().date()
        ref_s = ref.strftime("%Y-%m-%d")
    lun, vie = week_range_lun_vie(ref)
    lun_s, vie_s = lun.strftime("%Y-%m-%d"), vie.strftime("%Y-%m-%d")
    hoy = now_mx().date()
    trad = {
        "Monday": "Lunes", "Tuesday": "Martes", "Wednesday": "Miercoles",
        "Thursday": "Jueves", "Friday": "Viernes", "Saturday": "Sabado", "Sunday": "Domingo",
    }

    tabs = ""
    for key, label in [("entregas", "Entregas maquilero"), ("salidas", "Salidas a maquila"), ("cumplimiento", "Cumplimiento")]:
        cls = "btn-primary" if vista == key else "btn-outline"
        tabs += '<a class="btn %s btn-sm" href="/agenda?vista=%s&fecha=%s">%s</a> ' % (cls, key, ref_s, label)
    nav_sem = (
        '<form method="GET" style="display:inline-flex;gap:.4rem;align-items:center;margin-left:.5rem">'
        '<input type="hidden" name="vista" value="' + vista + '">'
        '<label style="margin:0;font-size:.85rem">Semana de</label>'
        '<input type="date" name="fecha" value="' + ref_s + '" style="margin:0;width:auto">'
        '<button type="submit" class="btn btn-outline btn-sm">Ver</button></form>'
    )
    header = (
        '<div class="card"><h1>Agenda maquila</h1>'
        '<p style="color:#64748b;margin-bottom:.5rem">Semana <strong>%s – %s</strong></p>'
        '<div style="margin:.5rem 0;display:flex;flex-wrap:wrap;gap:.4rem;align-items:center">%s %s</div></div>'
        % (lun.strftime("%d/%m/%Y"), vie.strftime("%d/%m/%Y"), tabs, nav_sem)
    )

    cols = (
        "id, numero_orden, modelo, color, tipo, maquilero, ubicacion, estado_actual, "
        "piezas_cortadas, piezas_enviadas, piezas_entregadas, bultos, "
        "fecha_salida_maquila, fecha_entrega_programada, fecha_entrega_maquila, reagendados, "
        "tela_reposicion_kg_salida, tela_reposicion_kg_regreso"
    )

    try:
        conn = get_db()
        cur = dcur(conn)
        ensure_tela_reposicion_cols(cur)
        try:
            conn.commit()
        except Exception:
            pass
    except Exception as e:
        return page("Agenda", header + '<div class="alert alert-err">Error de conexion: %s</div>' % e, session)

    body_mid = ""
    try:
        if vista == "salidas":
            cur.execute(
                "SELECT " + cols + " FROM ordenes WHERE fecha_salida_maquila IS NOT NULL "
                "AND fecha_salida_maquila != '' AND fecha_salida_maquila >= " + ph() +
                " AND fecha_salida_maquila <= " + ph() + " ORDER BY fecha_salida_maquila, numero_orden",
                (lun_s, vie_s)
            )
            all_ords = cur.fetchall() or []
            by_day = {}
            for o in all_ords:
                d = (o.get("fecha_salida_maquila") or "")[:10]
                by_day.setdefault(d, []).append(o)
            cards = ""
            for i in range(5):  # lun-vie
                f = lun + timedelta(days=i)
                fs = f.strftime("%Y-%m-%d")
                ords = by_day.get(fs, [])
                n = len(ords)
                piezas = sum(int(o.get("piezas_enviadas") or o.get("piezas_cortadas") or 0) for o in ords)
                bultos_t = sum(int(o.get("bultos") or 0) for o in ords)
                hoy_b = ' <span class="badge badge-info">HOY</span>' if fs == hoy.strftime("%Y-%m-%d") else ""
                rows = "".join(
                    '<tr><td><strong>%s</strong> %s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>'
                    '<td><a href="/orden/%s" class="btn btn-outline btn-sm">Ver</a></td></tr>' % (
                        o.get("numero_orden"), badge_tipo(o.get("tipo")),
                        o.get("maquilero") or "—",
                        o.get("modelo") or "—",
                        o.get("piezas_enviadas") or o.get("piezas_cortadas") or 0,
                        int(o.get("bultos") or 0),
                        fmt_kg(o.get("tela_reposicion_kg_salida")),
                        o.get("id")
                    ) for o in ords
                )
                border = "border:2px solid #3b82f6;" if fs == hoy.strftime("%Y-%m-%d") else ""
                cards += (
                    '<div class="card" style="%s">'
                    '<div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:.4rem;margin-bottom:.5rem">'
                    '<h2 style="margin:0;font-size:1rem">%s %s%s</h2>'
                    '<span>%s ord · %s pzas · %s bultos</span></div>%s</div>'
                ) % (
                    border, trad.get(f.strftime("%A"), ""), f.strftime("%d/%m/%Y"), hoy_b,
                    n, piezas, bultos_t,
                    ("<table style='font-size:.8rem'><thead><tr><th>Orden</th><th>Maquilero</th><th>Modelo</th>"
                     "<th>Piezas</th><th>Bultos</th><th>Kg tela</th><th></th></tr></thead><tbody>" + rows + "</tbody></table>")
                    if rows else "<p style='color:#94a3b8'>Sin salidas</p>"
                )
            body_mid = cards

        elif vista == "cumplimiento":
            mes_s = (request.args.get("mes") or ref.strftime("%Y-%m")).strip()
            filtro_maq = (request.args.get("maquilero") or "").strip()
            try:
                anio, mes_n = int(mes_s[:4]), int(mes_s[5:7])
                mes_ini = datetime(anio, mes_n, 1).date()
                if mes_n == 12:
                    mes_fin = datetime(anio + 1, 1, 1).date() - timedelta(days=1)
                else:
                    mes_fin = datetime(anio, mes_n + 1, 1).date() - timedelta(days=1)
            except Exception:
                mes_ini = ref.replace(day=1)
                if mes_ini.month == 12:
                    mes_fin = mes_ini.replace(year=mes_ini.year + 1, month=1, day=1) - timedelta(days=1)
                else:
                    mes_fin = mes_ini.replace(month=mes_ini.month + 1, day=1) - timedelta(days=1)
                mes_s = mes_ini.strftime("%Y-%m")
            mi_s, mf_s = mes_ini.strftime("%Y-%m-%d"), mes_fin.strftime("%Y-%m-%d")

            if mes_ini.month == 1:
                prev_m = mes_ini.replace(year=mes_ini.year - 1, month=12)
            else:
                prev_m = mes_ini.replace(month=mes_ini.month - 1)
            if mes_ini.month == 12:
                next_m = mes_ini.replace(year=mes_ini.year + 1, month=1)
            else:
                next_m = mes_ini.replace(month=mes_ini.month + 1)

            # Lista de maquileros
            cur.execute(
                "SELECT DISTINCT maquilero FROM ordenes WHERE maquilero IS NOT NULL AND maquilero != '' ORDER BY maquilero"
            )
            lista_maq = []
            for r in (cur.fetchall() or []):
                m = r.get("maquilero") if isinstance(r, dict) else r[0]
                if m:
                    lista_maq.append(m)

            # Inventario actual
            cur.execute(
                "SELECT " + cols + " FROM ordenes WHERE "
                "maquilero IS NOT NULL AND maquilero != '' "
                "AND (COALESCE(ubicacion,'') = 'Maquila' OR estado_actual IN "
                "('Enviado_Maquila','En_Maquila','Entregado_Parcial','Terminado')) "
                "ORDER BY maquilero, numero_orden LIMIT 1000"
            )
            inv_ords = cur.fetchall() or []
            inv = {}
            for o in inv_ords:
                maq = (o.get("maquilero") or "Sin maquilero").strip() or "Sin maquilero"
                if filtro_maq and maq != filtro_maq:
                    continue
                st = inv.setdefault(maq, {
                    "ord_total": 0, "ord_pend": 0, "ord_ent": 0,
                    "pzas_env": 0, "pzas_ent": 0, "pzas_pend": 0, "detalle_taller": []
                })
                p_env = int(o.get("piezas_enviadas") or o.get("piezas_cortadas") or 0)
                p_ent = int(o.get("piezas_entregadas") or 0)
                p_pend = max(0, p_env - p_ent)
                st["ord_total"] += 1
                st["pzas_env"] += p_env
                st["pzas_ent"] += p_ent
                st["pzas_pend"] += p_pend
                if p_pend > 0 or not (o.get("fecha_entrega_maquila") or "").strip():
                    st["ord_pend"] += 1
                else:
                    st["ord_ent"] += 1
                st["detalle_taller"].append({
                    "id": o.get("id"), "orden": o.get("numero_orden"),
                    "modelo": o.get("modelo") or "—", "color": o.get("color") or "—",
                    "tipo": o.get("tipo") or "Programa",
                    "p_env": p_env, "p_ent": p_ent, "p_pend": p_pend,
                    "estado": o.get("estado_actual") or "—",
                    "f_real": (o.get("fecha_entrega_maquila") or "")[:10] or "—",
                })

            # Movimiento del mes
            cur.execute(
                "SELECT " + cols + " FROM ordenes WHERE "
                "(fecha_entrega_programada IS NOT NULL AND fecha_entrega_programada != '' "
                " AND fecha_entrega_programada >= " + ph() + " AND fecha_entrega_programada <= " + ph() + ") "
                "OR (fecha_entrega_maquila IS NOT NULL AND fecha_entrega_maquila != '' "
                " AND fecha_entrega_maquila >= " + ph() + " AND fecha_entrega_maquila <= " + ph() + ") "
                "ORDER BY maquilero, fecha_entrega_programada, numero_orden LIMIT 800",
                (mi_s, mf_s, mi_s, mf_s)
            )
            ords = cur.fetchall() or []
            by_maq = {}
            for o in ords:
                maq = (o.get("maquilero") or "Sin maquilero").strip() or "Sin maquilero"
                if filtro_maq and maq != filtro_maq:
                    continue
                st = by_maq.setdefault(maq, {
                    "total": 0, "entregadas": 0, "a_tiempo": 0, "tarde": 0, "pendiente": 0,
                    "reagendados": 0, "piezas_env": 0, "piezas_ent": 0, "piezas_pend": 0,
                    "importe": 0.0, "detalle": []
                })
                st["total"] += 1
                st["reagendados"] += int(o.get("reagendados") or 0)
                p_env = int(o.get("piezas_enviadas") or o.get("piezas_cortadas") or 0)
                p_ent = int(o.get("piezas_entregadas") or 0)
                p_pend = max(0, p_env - p_ent)
                st["piezas_env"] += p_env
                st["piezas_ent"] += p_ent
                st["piezas_pend"] += p_pend
                pr = get_precio_modelo(o.get("modelo"), o.get("color"), cur)
                imp = calc_importe_maquila(pr, p_ent)
                st["importe"] += imp["total"]
                f_prog = (o.get("fecha_entrega_programada") or "")[:10]
                f_real = (o.get("fecha_entrega_maquila") or "")[:10]
                if f_real:
                    st["entregadas"] += 1
                    if f_prog and f_real <= f_prog:
                        st["a_tiempo"] += 1
                        res, badge = "A tiempo", "badge-ok"
                    else:
                        st["tarde"] += 1
                        res, badge = ("Tarde" if f_prog else "Entregado"), "badge-warn"
                else:
                    st["pendiente"] += 1
                    res, badge = "Pendiente", "badge-pend"
                st["detalle"].append({
                    "orden": o.get("numero_orden"), "id": o.get("id"),
                    "modelo": o.get("modelo") or "—", "color": o.get("color") or "—",
                    "tipo": o.get("tipo") or "Programa",
                    "prog": f_prog or "—", "real": f_real or "—",
                    "reag": int(o.get("reagendados") or 0),
                    "p_env": p_env, "p_ent": p_ent, "p_pend": p_pend,
                    "importe": imp["total"],
                    "res": res, "badge": badge,
                })

            # Serie AÑO completo (ene-dic del año del mes seleccionado)
            chart_labels = []
            chart_pzas = []
            chart_money = []
            chart_ords = []
            chart_tiempo = []
            anio_sel = mes_ini.year
            precios_map = {}
            try:
                cur.execute("SELECT modelo, color, precio_sin_iva FROM precios_maquila")
                for r in (cur.fetchall() or []):
                    if isinstance(r, dict):
                        k = ((r.get("modelo") or "").strip().lower() + "|" + (r.get("color") or "").strip().lower())
                        precios_map[k] = float(r.get("precio_sin_iva") or 0)
                    else:
                        k = (str(r[0] or "").lower() + "|" + str(r[1] or "").lower())
                        precios_map[k] = float(r[2] or 0)
            except Exception:
                pass

            meses_es = {1:"Ene",2:"Feb",3:"Mar",4:"Abr",5:"May",6:"Jun",
                        7:"Jul",8:"Ago",9:"Sep",10:"Oct",11:"Nov",12:"Dic"}
            meses_es_full = {1:"Enero",2:"Febrero",3:"Marzo",4:"Abril",5:"Mayo",6:"Junio",
                        7:"Julio",8:"Agosto",9:"Septiembre",10:"Octubre",11:"Noviembre",12:"Diciembre"}

            year_rows_data = []  # for HTML table
            y_tot_ord = y_tot_pz = y_tot_mon = 0
            y_tot_tiempo = y_tot_tarde = y_tot_reag = 0

            for m in range(1, 13):
                d0 = datetime(anio_sel, m, 1).date()
                if m == 12:
                    d1 = datetime(anio_sel + 1, 1, 1).date() - timedelta(days=1)
                else:
                    d1 = datetime(anio_sel, m + 1, 1).date() - timedelta(days=1)
                s0, s1 = d0.strftime("%Y-%m-%d"), d1.strftime("%Y-%m-%d")
                # entregas reales del mes
                sql = (
                    "SELECT modelo, color, piezas_entregadas, maquilero, fecha_entrega_programada, "
                    "fecha_entrega_maquila, reagendados, numero_orden FROM ordenes WHERE "
                    "fecha_entrega_maquila IS NOT NULL AND fecha_entrega_maquila != '' "
                    "AND fecha_entrega_maquila >= " + ph() + " AND fecha_entrega_maquila <= " + ph()
                )
                params = [s0, s1]
                if filtro_maq:
                    sql += " AND maquilero = " + ph()
                    params.append(filtro_maq)
                cur.execute(sql, tuple(params))
                rows_m = cur.fetchall() or []
                pz = 0
                mon = 0.0
                n_ord = 0
                n_tiempo = 0
                n_tarde = 0
                n_reag = 0
                for r in rows_m:
                    if isinstance(r, dict):
                        pe = int(r.get("piezas_entregadas") or 0)
                        mod = (r.get("modelo") or "").strip().lower()
                        col = (r.get("color") or "").strip().lower()
                        f_prog = (r.get("fecha_entrega_programada") or "")[:10]
                        f_real = (r.get("fecha_entrega_maquila") or "")[:10]
                        n_reag += int(r.get("reagendados") or 0)
                    else:
                        pe = int(r[2] or 0)
                        mod = (str(r[0] or "")).strip().lower()
                        col = (str(r[1] or "")).strip().lower()
                        f_prog = (str(r[4] or "") if len(r) > 4 else "")[:10]
                        f_real = (str(r[5] or "") if len(r) > 5 else "")[:10]
                        n_reag += int(r[6] or 0) if len(r) > 6 else 0
                    n_ord += 1
                    pz += pe
                    pr = precios_map.get(mod + "|" + col, precios_map.get(mod + "|", 0.0))
                    mon += calc_importe_maquila(pr, pe)["total"]
                    if f_real:
                        if f_prog and f_real <= f_prog:
                            n_tiempo += 1
                        else:
                            n_tarde += 1
                # tambien salidas del mes (flujo)
                sql2 = (
                    "SELECT COALESCE(SUM(COALESCE(piezas_enviadas, piezas_cortadas, 0)),0) as pe, COUNT(*) as c "
                    "FROM ordenes WHERE fecha_salida_maquila IS NOT NULL AND fecha_salida_maquila != '' "
                    "AND fecha_salida_maquila >= " + ph() + " AND fecha_salida_maquila <= " + ph()
                )
                p2 = [s0, s1]
                if filtro_maq:
                    sql2 += " AND maquilero = " + ph()
                    p2.append(filtro_maq)
                cur.execute(sql2, tuple(p2))
                row_sal = cur.fetchone()
                if isinstance(row_sal, dict):
                    sal_pzas = int(float(row_sal.get("pe") or 0))
                    sal_ords = int(row_sal.get("c") or 0)
                else:
                    sal_pzas = int(float(row_sal[0] or 0)) if row_sal else 0
                    sal_ords = int(row_sal[1] or 0) if row_sal and len(row_sal) > 1 else 0

                chart_labels.append(meses_es.get(m, str(m)))
                chart_pzas.append(pz)
                chart_money.append(round(mon, 2))
                chart_ords.append(n_ord)
                chart_tiempo.append(n_tiempo)
                year_rows_data.append({
                    "mes": m, "nombre": meses_es_full.get(m, str(m)),
                    "ords_ent": n_ord, "pzas_ent": pz, "dinero": mon,
                    "a_tiempo": n_tiempo, "tarde": n_tarde, "reag": n_reag,
                    "ords_sal": sal_ords, "pzas_sal": sal_pzas,
                    "mes_key": d0.strftime("%Y-%m"),
                })
                y_tot_ord += n_ord
                y_tot_pz += pz
                y_tot_mon += mon
                y_tot_tiempo += n_tiempo
                y_tot_tarde += n_tarde
                y_tot_reag += n_reag

            # Tabla HTML del año
            year_table_rows = ""
            for yd in year_rows_data:
                is_cur = (yd["mes"] == mes_ini.month)
                style = "background:#eff6ff;" if is_cur else ""
                link = "/agenda?vista=cumplimiento&mes=%s&maquilero=%s" % (yd["mes_key"], filtro_maq)
                year_table_rows += (
                    '<tr style="%s"><td><a href="%s"><strong>%s</strong></a></td>'
                    "<td>%s</td><td>%s</td>"
                    "<td style='color:#059669'><strong>%s</strong></td><td style='color:#059669'><strong>%s</strong></td>"
                    "<td>$%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                ) % (
                    style, link, yd["nombre"],
                    yd["ords_sal"], yd["pzas_sal"],
                    yd["ords_ent"], yd["pzas_ent"],
                    "{:,.2f}".format(yd["dinero"]),
                    yd["a_tiempo"], yd["tarde"], yd["reag"]
                )
            year_table_rows += (
                "<tr style='background:#f1f5f9;font-weight:700'>"
                "<td>TOTAL %s</td><td colspan=2></td>"
                "<td>%s</td><td>%s</td><td>$%s</td>"
                "<td>%s</td><td>%s</td><td>%s</td></tr>"
            ) % (
                anio_sel, y_tot_ord, y_tot_pz, "{:,.2f}".format(y_tot_mon),
                y_tot_tiempo, y_tot_tarde, y_tot_reag
            )
            pct_anio = (y_tot_tiempo / y_tot_ord * 100) if y_tot_ord else 0
            year_html = (
                '<div class="card"><h2>Flujo del año %s — %s</h2>'
                '<p style="font-size:.82rem;color:#64748b;margin-bottom:.5rem">'
                'Cada fila es un mes. <strong>Salidas</strong> = lo que se envió a maquila. '
                '<strong>Entregas</strong> = lo que regresó el maquilero. '
                'Clic en el mes para ver el detalle. '
                'Cumplimiento a tiempo del año: <strong>%.0f%%</strong> (%s de %s entregas).</p>'
                '<table style="font-size:.82rem"><thead><tr>'
                '<th>Mes</th><th>Ord. salieron</th><th>Pzas salieron</th>'
                '<th>Ord. entregadas</th><th>Pzas entregadas</th><th>Pago $ c/IVA</th>'
                '<th>A tiempo</th><th>Tarde</th><th>Reag.</th>'
                '</tr></thead><tbody>%s</tbody></table></div>'
            ) % (
                anio_sel, (filtro_maq or "Todos"),
                pct_anio, y_tot_tiempo, y_tot_ord,
                year_table_rows
            )

            titulo_filtro = filtro_maq if filtro_maq else "Todos los maquileros"
            titulo_mes = "%s %s" % (meses_es_full.get(mes_ini.month, ""), mes_ini.year)

            opts_maq = '<option value="">— Todos —</option>'
            for m in lista_maq:
                sel = " selected" if m == filtro_maq else ""
                opts_maq += '<option value="%s"%s>%s</option>' % (m, sel, m)

            nav_mes = (
                '<div class="card" style="margin-bottom:.8rem">'
                '<form method="GET" style="display:flex;flex-wrap:wrap;gap:.5rem;align-items:flex-end">'
                '<input type="hidden" name="vista" value="cumplimiento">'
                '<div><label>Maquilero</label><select name="maquilero" style="min-width:180px">%s</select></div>'
                '<div><label>Mes (define el año)</label><input type="month" name="mes" value="%s"></div>'
                '<button type="submit" class="btn btn-primary btn-sm">Filtrar</button> '
                '<a class="btn btn-outline btn-sm" href="/agenda?vista=cumplimiento">Limpiar</a>'
                '<a class="btn btn-outline btn-sm" href="/agenda?vista=cumplimiento&mes=%s&maquilero=%s">← Mes ant.</a>'
                '<a class="btn btn-outline btn-sm" href="/agenda?vista=cumplimiento&mes=%s&maquilero=%s">Mes sig. →</a>'
                '</form>'
                '<p style="margin-top:.5rem;font-size:.9rem">Viendo: <strong>%s</strong> · <strong>%s</strong> · Año <strong>%s</strong></p></div>'
            ) % (
                opts_maq, mes_s,
                prev_m.strftime("%Y-%m"), filtro_maq,
                next_m.strftime("%Y-%m"), filtro_maq,
                titulo_filtro, titulo_mes, anio_sel
            )

            # Inventario rows
            gi_ord = gi_pend_o = gi_ent_o = gi_env = gi_ent = gi_pend_p = 0
            inv_rows = ""
            for maq in sorted(inv.keys()):
                s = inv[maq]
                inv_rows += (
                    "<tr><td><strong>%s</strong></td>"
                    "<td>%s</td><td style='color:#d97706'><strong>%s</strong></td><td style='color:#059669'>%s</td>"
                    "<td>%s</td><td style='color:#059669'>%s</td>"
                    "<td style='color:#dc2626'><strong>%s</strong></td></tr>"
                ) % (maq, s["ord_total"], s["ord_pend"], s["ord_ent"], s["pzas_env"], s["pzas_ent"], s["pzas_pend"])
                gi_ord += s["ord_total"]; gi_pend_o += s["ord_pend"]; gi_ent_o += s["ord_ent"]
                gi_env += s["pzas_env"]; gi_ent += s["pzas_ent"]; gi_pend_p += s["pzas_pend"]
            if not inv_rows:
                inv_rows = "<tr><td colspan=7>Sin ordenes en taller</td></tr>"
            else:
                inv_rows += (
                    "<tr style='background:#f1f5f9;font-weight:700'>"
                    "<td>TOTAL</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                    "<td style='color:#dc2626'>%s</td></tr>"
                ) % (gi_ord, gi_pend_o, gi_ent_o, gi_env, gi_ent, gi_pend_p)

            # Resumen mes
            rows_c = ""
            tot_ord = tot_ent = tot_pen = tot_reag = tot_pe = tot_pt = tot_pp = 0
            tot_imp = 0.0
            for maq, st in sorted(by_maq.items()):
                pct = (st["entregadas"] / st["total"] * 100) if st["total"] else 0
                rows_c += (
                    "<tr><td><strong>%s</strong></td>"
                    "<td>%s</td><td style='color:#059669'>%s</td><td style='color:#d97706'>%s</td>"
                    "<td>%s</td><td style='color:#059669'>%s</td><td style='color:#dc2626'><strong>%s</strong></td>"
                    "<td>$%s</td><td>%s</td><td><strong>%.0f%%</strong></td></tr>"
                ) % (
                    maq, st["total"], st["entregadas"], st["pendiente"],
                    st["piezas_env"], st["piezas_ent"], st["piezas_pend"],
                    "{:,.2f}".format(st["importe"]), st["reagendados"], pct
                )
                tot_ord += st["total"]; tot_ent += st["entregadas"]; tot_pen += st["pendiente"]
                tot_reag += st["reagendados"]; tot_pe += st["piezas_env"]; tot_pt += st["piezas_ent"]
                tot_pp += st["piezas_pend"]; tot_imp += st["importe"]
            if not rows_c:
                rows_c = "<tr><td colspan=10>Sin datos en este mes</td></tr>"
            else:
                rows_c += (
                    "<tr style='background:#f1f5f9;font-weight:700'>"
                    "<td>TOTAL MES</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                    "<td style='color:#dc2626'>%s</td><td>$%s</td><td>%s</td><td></td></tr>"
                ) % (tot_ord, tot_ent, tot_pen, tot_pe, tot_pt, tot_pp, "{:,.2f}".format(tot_imp), tot_reag)

            cards_sum = (
                '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:.55rem;margin-bottom:1rem">'
                '<div class="card" style="margin:0;text-align:center;padding:.75rem">'
                '<div style="font-size:.72rem;color:#64748b">Ordenes en taller</div>'
                '<div style="font-size:1.35rem;font-weight:700">%s</div></div>'
                '<div class="card" style="margin:0;text-align:center;padding:.75rem">'
                '<div style="font-size:.72rem;color:#64748b">Ord. pendientes</div>'
                '<div style="font-size:1.35rem;font-weight:700;color:#d97706">%s</div></div>'
                '<div class="card" style="margin:0;text-align:center;padding:.75rem">'
                '<div style="font-size:.72rem;color:#64748b">Pzas pendientes</div>'
                '<div style="font-size:1.35rem;font-weight:700;color:#dc2626">%s</div></div>'
                '<div class="card" style="margin:0;text-align:center;padding:.75rem">'
                '<div style="font-size:.72rem;color:#64748b">Pzas entregadas (mes)</div>'
                '<div style="font-size:1.35rem;font-weight:700;color:#059669">%s</div></div>'
                '<div class="card" style="margin:0;text-align:center;padding:.75rem">'
                '<div style="font-size:.72rem;color:#64748b">Pago mes (c/IVA)</div>'
                '<div style="font-size:1.15rem;font-weight:700;color:#059669">$%s</div></div>'
                '<div class="card" style="margin:0;text-align:center;padding:.75rem">'
                '<div style="font-size:.72rem;color:#64748b">Pzas año %s</div>'
                '<div style="font-size:1.15rem;font-weight:700">%s</div></div>'
                '</div>'
            ) % (gi_ord, gi_pend_o, gi_pend_p, tot_pt, "{:,.2f}".format(tot_imp), anio_sel, y_tot_pz)

            chart_html = (
                '<div class="card"><h2>Año %s — %s</h2>'
                '<p style="font-size:.8rem;color:#64748b;margin-bottom:.5rem">'
                'Flujo mensual: piezas entregadas (barras) y pago con IVA (línea). '
                'Total año: <strong>%s pzas</strong> · <strong>$%s</strong> · <strong>%s ordenes</strong>.</p>'
                '<canvas id="chartCumplMaq" height="120"></canvas></div>'
                '<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>'
                '<script>'
                'const ctxC=document.getElementById("chartCumplMaq");'
                'if(ctxC){new Chart(ctxC,{type:"bar",data:{labels:%s,datasets:['
                '{label:"Piezas entregadas",data:%s,backgroundColor:"#3b82f6",yAxisID:"y"},'
                '{label:"Ordenes entregadas",data:%s,backgroundColor:"#93c5fd",yAxisID:"y"},'
                '{label:"Dinero $ c/IVA",data:%s,type:"line",borderColor:"#059669",backgroundColor:"rgba(5,150,105,.15)",'
                'tension:.3,yAxisID:"y1",fill:true}'
                ']},options:{responsive:true,interaction:{mode:"index",intersect:false},'
                'scales:{y:{type:"linear",position:"left",title:{display:true,text:"Piezas / Ordenes"}},'
                'y1:{type:"linear",position:"right",grid:{drawOnChartArea:false},title:{display:true,text:"Pesos $"}}}'
                '}});}'
                '</script>'
            ) % (
                anio_sel, titulo_filtro,
                y_tot_pz, "{:,.2f}".format(y_tot_mon), y_tot_ord,
                json.dumps(chart_labels, ensure_ascii=False),
                json.dumps(chart_pzas),
                json.dumps(chart_ords),
                json.dumps(chart_money),
            )

            # detalle taller (cuando hay filtro)
            det_taller = ""
            if filtro_maq and filtro_maq in inv:
                drows = "".join(
                    "<tr><td><a href='/orden/%s'><strong>%s</strong></a> %s</td>"
                    "<td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                    "<td style='color:#dc2626'><strong>%s</strong></td><td>%s</td><td>%s</td></tr>" % (
                        d["id"], d["orden"], badge_tipo(d.get("tipo")),
                        d["modelo"], d["color"],
                        d["p_env"], d["p_ent"], d["p_pend"], d["estado"], d["f_real"]
                    ) for d in inv[filtro_maq]["detalle_taller"]
                )
                det_taller = (
                    '<div class="card"><h2>Qué tiene en taller: %s</h2>'
                    '<table style="font-size:.8rem"><thead><tr>'
                    '<th>Orden</th><th>Modelo</th><th>Color</th><th>Env.</th><th>Ent.</th><th>Pend.</th>'
                    '<th>Estado</th><th>Entrega real</th></tr></thead><tbody>%s</tbody></table></div>'
                ) % (filtro_maq, drows or "<tr><td colspan=8>Vacío</td></tr>")

            det = ""
            for maq, st in sorted(by_maq.items()):
                drows = "".join(
                    "<tr><td><a href='/orden/%s'><strong>%s</strong></a> %s</td>"
                    "<td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                    "<td style='color:#dc2626'><strong>%s</strong></td>"
                    "<td>$%s</td><td>%s</td><td>%s</td><td>%s</td>"
                    "<td><span class='badge %s'>%s</span></td></tr>" % (
                        d["id"], d["orden"], badge_tipo(d.get("tipo")), d["modelo"], d["color"],
                        d["p_env"], d["p_ent"], d["p_pend"],
                        "{:,.2f}".format(d["importe"]),
                        d["prog"], d["real"], d["reag"], d["badge"], d["res"]
                    ) for d in st["detalle"]
                )
                det += (
                    '<div class="card"><h2>%s — mes %s</h2>'
                    '<p style="font-size:.85rem;margin-bottom:.5rem">'
                    '<strong>%s</strong> ordenes · '
                    '<span style="color:#059669">%s entregadas</span> · '
                    '<span style="color:#d97706">%s pendientes</span> · '
                    '%s reagendados · '
                    'Pzas: %s env − %s ent = <span style="color:#dc2626"><strong>%s pend</strong></span> · '
                    'Pago: <strong>$%s</strong></p>'
                    '<table style="font-size:.8rem"><thead><tr>'
                    '<th>Orden</th><th>Modelo</th><th>Color</th><th>Env.</th><th>Ent.</th><th>Pend.</th>'
                    '<th>Importe</th><th>Programada</th><th>Real</th><th>Reag.</th><th>Resultado</th>'
                    '</tr></thead><tbody>%s</tbody></table></div>'
                ) % (
                    maq, titulo_mes, st["total"], st["entregadas"], st["pendiente"], st["reagendados"],
                    st["piezas_env"], st["piezas_ent"], st["piezas_pend"],
                    "{:,.2f}".format(st["importe"]), drows
                )

            body_mid = (
                nav_mes + cards_sum + year_html + chart_html
                + '<div class="card"><h2>En taller ahora %s</h2>'
                '<p style="font-size:.82rem;color:#64748b;margin-bottom:.5rem">'
                'Inventario actual. <strong>Pendientes = enviadas − entregadas</strong>.</p>'
                '<table style="font-size:.82rem"><thead><tr>'
                '<th>Maquilero</th><th>Ordenes</th><th>Ord. pend.</th><th>Ord. ent.</th>'
                '<th>Pzas env.</th><th>Pzas ent.</th><th>Pzas pend.</th>'
                '</tr></thead><tbody>%s</tbody></table></div>'
                % (("— " + filtro_maq if filtro_maq else ""), inv_rows)
                + det_taller
                + '<div class="card"><h2>Resumen del mes — %s</h2>'
                '<table style="font-size:.82rem"><thead><tr>'
                '<th>Maquilero</th><th>Ordenes</th><th>Entregadas</th><th>Pendientes</th>'
                '<th>Pzas env.</th><th>Pzas ent.</th><th>Pzas pend.</th>'
                '<th>Pago $</th><th>Reag.</th><th>%% entreg.</th>'
                '</tr></thead><tbody>%s</tbody></table></div>'
                % (titulo_mes, rows_c)
                + det
            )


        else:
            # entregas programadas - UNA consulta
            cur.execute(
                "SELECT " + cols + " FROM ordenes WHERE fecha_entrega_programada IS NOT NULL "
                "AND fecha_entrega_programada != '' AND fecha_entrega_programada >= " + ph() +
                " AND fecha_entrega_programada <= " + ph() +
                " ORDER BY fecha_entrega_programada, maquilero, numero_orden LIMIT 300",
                (lun_s, vie_s)
            )
            all_ords = cur.fetchall() or []
            # precios en lote (1 query) solo admin/gerente
            precios = {}
            show_imp = is_admin_or_gerente()
            if show_imp and all_ords:
                try:
                    cur.execute("SELECT modelo, color, precio_sin_iva FROM precios_maquila")
                    for r in (cur.fetchall() or []):
                        if isinstance(r, dict):
                            mod = (r.get("modelo") or "").strip()
                            col = (r.get("color") or "").strip()
                            pr = float(r.get("precio_sin_iva") or 0)
                        else:
                            mod = (str(r[0]) if r[0] else "").strip()
                            col = (str(r[1]) if len(r) > 2 and r[1] else "").strip()
                            pr = float(r[2] if len(r) > 2 else (r[1] or 0))
                        precios[mod.lower() + "|" + col.lower()] = pr
                except Exception:
                    precios = {}

            by_day = {}
            for o in all_ords:
                d = (o.get("fecha_entrega_programada") or "")[:10]
                by_day.setdefault(d, []).append(o)

            cards = ""
            for i in range(5):
                f = lun + timedelta(days=i)
                fs = f.strftime("%Y-%m-%d")
                ords = by_day.get(fs, [])
                n = len(ords)
                piezas = sum(int(o.get("piezas_enviadas") or o.get("piezas_cortadas") or 0) for o in ords)
                bultos_t = sum(int(o.get("bultos") or 0) for o in ords)
                hoy_b = ' <span class="badge badge-info">HOY</span>' if fs == hoy.strftime("%Y-%m-%d") else ""
                rows = ""
                for o in ords:
                    f_real = (o.get("fecha_entrega_maquila") or "")[:10]
                    reag = int(o.get("reagendados") or 0)
                    if f_real:
                        est = '<span class="badge badge-ok">A tiempo</span>' if f_real <= fs else '<span class="badge badge-warn">Tarde</span>'
                    else:
                        est = '<span class="badge badge-pend">Pendiente</span>'
                    if show_imp:
                        pzas_e = int(o.get("piezas_entregadas") or 0) or int(o.get("piezas_enviadas") or o.get("piezas_cortadas") or 0)
                        mod = (o.get("modelo") or "").strip().lower()
                        col = (o.get("color") or "").strip().lower()
                        pr_u = precios.get(mod + "|" + col, precios.get(mod + "|", 0.0))
                        imp_a = calc_importe_maquila(pr_u, pzas_e)
                        col_imp = "$%.2f" % imp_a["total"]
                    else:
                        col_imp = "—"
                    rows += (
                        "<tr><td><strong>%s</strong> %s</td><td>%s</td><td>%s</td><td>%s</td>"
                        "<td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                        '<td><a href="/orden/%s" class="btn btn-outline btn-sm">Ver</a></td></tr>'
                    ) % (
                        o.get("numero_orden"), badge_tipo(o.get("tipo")),
                        o.get("maquilero") or "—",
                        o.get("modelo") or "—",
                        o.get("piezas_enviadas") or o.get("piezas_cortadas") or 0,
                        fmt_kg(o.get("tela_reposicion_kg_salida")),
                        fmt_kg(o.get("tela_reposicion_kg_regreso")),
                        col_imp,
                        f_real or "—",
                        ("x" + str(reag)) if reag else "—",
                        est,
                        o.get("id")
                    )
                border = "border:2px solid #3b82f6;" if fs == hoy.strftime("%Y-%m-%d") else ""
                cards += (
                    '<div class="card" style="%s">'
                    '<div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:.4rem;margin-bottom:.5rem">'
                    '<h2 style="margin:0;font-size:1rem">%s %s%s</h2>'
                    '<span>%s ord · %s pzas</span></div>%s</div>'
                ) % (
                    border, trad.get(f.strftime("%A"), ""), f.strftime("%d/%m/%Y"), hoy_b,
                    n, piezas,
                    ("<table style='font-size:.8rem'><thead><tr>"
                     "<th>Orden</th><th>Maquilero</th><th>Modelo</th><th>Piezas</th>"
                     "<th>Kg salió</th><th>Kg regresa</th>"
                     "<th>Importe</th><th>Ent. real</th><th>Reag.</th><th>Estado</th><th></th>"
                     "</tr></thead><tbody>" + rows + "</tbody></table>")
                    if rows else "<p style='color:#94a3b8'>Sin entregas programadas</p>"
                )
            body_mid = cards
    except Exception as e:
        print("agenda error:", e)
        body_mid = '<div class="alert alert-err">Error al cargar agenda: %s</div>' % e
    finally:
        try:
            conn.close()
        except Exception:
            pass

    return page("Agenda", header + body_mid, session)



@app.route("/estadisticas")
@login_required
@admin_gerente_required
def estadisticas():
    tendido_prod, tendido_pers, tendido_tela, tendido_dia = [], [], [], []
    conn = get_db(); cur = dcur(conn)
    lun, vie = week_range_lun_vie()
    mini, mfin = month_range()
    lun_s, vie_s = lun.strftime("%Y-%m-%d"), vie.strftime("%Y-%m-%d")
    mini_s, mfin_s = mini.strftime("%Y-%m-%d"), mfin.strftime("%Y-%m-%d")
    q = "SELECT COALESCE(SUM(piezas_cortadas),0) as pzas, COUNT(*) as n FROM ordenes WHERE fecha_final_corte>=" + ph() + " AND fecha_final_corte<=" + ph()
    cur.execute(q, (lun_s, vie_s))
    row = cur.fetchone()
    corte_sem_p = int(row["pzas"] if isinstance(row, dict) else row[0] or 0)
    corte_sem_n = int(row["n"] if isinstance(row, dict) else row[1] or 0)
    cur.execute(q, (mini_s, mfin_s))
    row = cur.fetchone()
    corte_mes_p = int(row["pzas"] if isinstance(row, dict) else row[0] or 0)
    corte_mes_n = int(row["n"] if isinstance(row, dict) else row[1] or 0)
    cur.execute("""SELECT maquilero, COUNT(*) as ordenes,
        COALESCE(SUM(COALESCE(piezas_enviadas, piezas_cortadas)),0) as enviadas,
        COALESCE(SUM(piezas_entregadas),0) as entregadas
        FROM ordenes WHERE maquilero IS NOT NULL AND maquilero != ''
        AND COALESCE(estado_actual,'') != 'Terminado'
        GROUP BY maquilero ORDER BY ordenes DESC""")
    activos = cur.fetchall()
    q2 = "SELECT maquilero, COUNT(*) as ordenes, COALESCE(SUM(piezas_entregadas),0) as pzas FROM ordenes WHERE fecha_entrega_maquila>=" + ph() + " AND fecha_entrega_maquila<=" + ph() + " AND maquilero IS NOT NULL AND maquilero != '' GROUP BY maquilero ORDER BY pzas DESC"
    cur.execute(q2, (lun_s, vie_s)); ent_sem = cur.fetchall()
    cur.execute(q2, (mini_s, mfin_s)); ent_mes = cur.fetchall()
    # By modelo / color
    cur.execute("""SELECT COALESCE(modelo,'(sin modelo)') as modelo, COUNT(*) as n,
        COALESCE(SUM(piezas_cortadas),0) as pzas FROM ordenes GROUP BY modelo ORDER BY pzas DESC LIMIT 15""")
    por_modelo = cur.fetchall()
    cur.execute("""SELECT COALESCE(color,'(sin color)') as color, COUNT(*) as n,
        COALESCE(SUM(piezas_cortadas),0) as pzas FROM ordenes GROUP BY color ORDER BY pzas DESC LIMIT 15""")
    por_color = cur.fetchall()
    cur.execute("""SELECT COALESCE(estado_actual,'(sin estado)') as est, COUNT(*) as n FROM ordenes GROUP BY estado_actual ORDER BY n DESC""")
    por_estado = cur.fetchall()
    

    try:
        cur.execute("SELECT * FROM tendidos ORDER BY id DESC LIMIT 500")
        all_t = cur.fetchall() or []
        pairs, persons = {}, {}
        por_tela = {}
        por_dia = {}
        for t in all_t:
            p1 = (t.get("persona1") or "").strip()
            p2 = (t.get("persona2") or "").strip()
            mins = minutos_tendido(t.get("fecha_inicio"), t.get("hora_inicio"), t.get("fecha_fin"), t.get("hora_fin"))
            bls = bloques_from_tendido(t)
            tot_bloques = len(bls)
            tot_metros = sum(metros_bloque(b) for b in bls)
            dia = (t.get("fecha_inicio") or "")[:10] or "sin fecha"
            if dia not in por_dia:
                por_dia[dia] = {"metros": 0.0, "bloques": 0, "n": 0, "mins": 0}
            por_dia[dia]["metros"] += tot_metros
            por_dia[dia]["bloques"] += tot_bloques
            por_dia[dia]["n"] += 1
            if mins is not None and mins > 0:
                por_dia[dia]["mins"] += mins
            for b in bls:
                tela = (b.get("tela") or "Sin tela").strip() or "Sin tela"
                color = (b.get("color") or "").strip()
                key_tela = tela + ((" / " + color) if color else "")
                m = metros_bloque(b)
                if key_tela not in por_tela:
                    por_tela[key_tela] = {"metros": 0.0, "bloques": 0, "lienzos": 0.0}
                por_tela[key_tela]["metros"] += m
                por_tela[key_tela]["bloques"] += 1
                por_tela[key_tela]["lienzos"] += parse_num(b.get("lienzos"))
            key = " + ".join(sorted([p for p in [p1, p2] if p]))
            if key:
                pairs.setdefault(key, {"mins": 0, "bloques": 0, "n": 0, "metros": 0.0})
                if mins is not None and mins > 0:
                    pairs[key]["mins"] += mins
                pairs[key]["bloques"] += tot_bloques
                pairs[key]["metros"] += tot_metros
                pairs[key]["n"] += 1
            for p in [p1, p2]:
                if not p:
                    continue
                persons.setdefault(p, {"mins": 0, "bloques": 0, "n": 0, "metros": 0.0})
                if mins is not None and mins > 0:
                    persons[p]["mins"] += mins
                persons[p]["bloques"] += tot_bloques
                persons[p]["metros"] += tot_metros
                persons[p]["n"] += 1
        tendido_prod = sorted(pairs.items(), key=lambda x: x[1].get("metros", 0), reverse=True)
        tendido_pers = sorted(persons.items(), key=lambda x: x[1].get("metros", 0), reverse=True)
        tendido_tela = sorted(por_tela.items(), key=lambda x: x[1]["metros"], reverse=True)
        tendido_dia = sorted(por_dia.items(), key=lambda x: x[0], reverse=True)
    except Exception as e:
        print("tendido stats", e)
        tendido_prod, tendido_pers, tendido_tela, tendido_dia = [], [], [], []

    conn.close()

    def gv(x, k, i=0):
        return x[k] if isinstance(x, dict) else x[i]

    labels_maq = [str(gv(x,"maquilero",0)) for x in activos]
    data_maq_ord = [int(gv(x,"ordenes",1) or 0) for x in activos]
    data_maq_env = [int(gv(x,"enviadas",2) or 0) for x in activos]
    data_maq_ent = [int(gv(x,"entregadas",3) or 0) for x in activos]
    labels_mod = [str(gv(x,"modelo",0)) for x in por_modelo]
    data_mod = [int(gv(x,"pzas",2) or 0) for x in por_modelo]
    labels_col = [str(gv(x,"color",0)) for x in por_color]
    data_col = [int(gv(x,"pzas",2) or 0) for x in por_color]
    labels_est = [str(gv(x,"est",0)) for x in por_estado]
    data_est = [int(gv(x,"n",1) or 0) for x in por_estado]
    labels_ent_sem = [str(gv(x,"maquilero",0)) for x in ent_sem]
    data_ent_sem = [int(gv(x,"pzas",2) or 0) for x in ent_sem]

    def rows_act(lista):
        if not lista: return "<tr><td colspan=4>Sin datos</td></tr>"
        r = ""
        for x in lista:
            env = int(gv(x,"enviadas",2) or 0); ent = int(gv(x,"entregadas",3) or 0)
            r += '<tr><td><strong>%s</strong></td><td>%s</td><td>%s</td><td>%s</td><td style="color:#d97706">%s</td></tr>' % (
                gv(x,"maquilero",0), gv(x,"ordenes",1), env, ent, env-ent)
        return r
    def rows_ent(lista):
        if not lista: return "<tr><td colspan=3>Sin datos</td></tr>"
        return "".join("<tr><td><strong>%s</strong></td><td>%s</td><td>%s</td></tr>" % (gv(x,"maquilero",0), gv(x,"ordenes",1), gv(x,"pzas",2)) for x in lista)

    chart_js = """
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script>
const c1=document.getElementById('cMaq');
if(c1){new Chart(c1,{type:'bar',data:{labels:%s,datasets:[
{label:'Ordenes activas',data:%s,backgroundColor:'#3b82f6'},
{label:'Piezas enviadas',data:%s,backgroundColor:'#f59e0b'},
{label:'Piezas entregadas',data:%s,backgroundColor:'#10b981'}
]},options:{responsive:true,plugins:{title:{display:true,text:'Maquileros activos'}}}});}
const c2=document.getElementById('cMod');
if(c2){new Chart(c2,{type:'bar',data:{labels:%s,datasets:[{label:'Piezas cortadas',data:%s,backgroundColor:'#6366f1'}]},
options:{indexAxis:'y',responsive:true,plugins:{title:{display:true,text:'Por modelo'}}}});}
const c3=document.getElementById('cCol');
if(c3){new Chart(c3,{type:'doughnut',data:{labels:%s,datasets:[{data:%s,backgroundColor:['#3b82f6','#10b981','#f59e0b','#ef4444','#8b5cf6','#ec4899','#14b8a6','#f97316']}]},
options:{responsive:true,plugins:{title:{display:true,text:'Por color'}}}});}
const c4=document.getElementById('cEst');
if(c4){new Chart(c4,{type:'pie',data:{labels:%s,datasets:[{data:%s,backgroundColor:['#fef3c7','#dbeafe','#ffedd5','#fde68a','#d1fae5','#e0e7ff']}]},
options:{responsive:true,plugins:{title:{display:true,text:'Ordenes por estado'}}}});}
const c5=document.getElementById('cEnt');
if(c5){new Chart(c5,{type:'bar',data:{labels:%s,datasets:[{label:'Piezas entregadas semana',data:%s,backgroundColor:'#059669'}]},
options:{responsive:true,plugins:{title:{display:true,text:'Entregas semana (lun-vie)'}}}});}
const c6=document.getElementById('cCorte');
if(c6){new Chart(c6,{type:'bar',data:{labels:['Esta semana','Este mes'],datasets:[{label:'Piezas cortadas',data:[%s,%s],backgroundColor:['#3b82f6','#1e40af']}]},
options:{responsive:true,plugins:{title:{display:true,text:'Produccion de corte'}}}});}
</script>
""" % (
        json.dumps(labels_maq, ensure_ascii=False), json.dumps(data_maq_ord), json.dumps(data_maq_env), json.dumps(data_maq_ent),
        json.dumps(labels_mod, ensure_ascii=False), json.dumps(data_mod),
        json.dumps(labels_col, ensure_ascii=False), json.dumps(data_col),
        json.dumps(labels_est, ensure_ascii=False), json.dumps(data_est),
        json.dumps(labels_ent_sem, ensure_ascii=False), json.dumps(data_ent_sem),
        corte_sem_p, corte_mes_p
    )

    body = (
        '<div class="card"><h1>Estadisticas descriptivas</h1>'
        '<p style="color:#64748b">Semana laboral: ' + lun.strftime("%d/%m") + " - " + vie.strftime("%d/%m/%Y") + " (lun-vie) | Mes: " + mini.strftime("%m/%Y") + "</p></div>"
        '<div class="card"><h2>Produccion de corte</h2>'
        '<p><strong>' + str(corte_sem_p) + "</strong> piezas esta semana (" + str(corte_sem_n) + " ordenes) · "
        "<strong>" + str(corte_mes_p) + "</strong> piezas este mes (" + str(corte_mes_n) + " ordenes)</p>"
        '<div style="max-width:480px;margin:1rem auto"><canvas id="cCorte"></canvas></div></div>'
        '<div class="card"><h2>Graficos</h2>'
        '<div style="display:grid;grid-template-columns:1fr 1fr;gap:1.2rem">'
        '<div><canvas id="cMaq"></canvas></div><div><canvas id="cMod"></canvas></div>'
        '<div><canvas id="cCol"></canvas></div><div><canvas id="cEst"></canvas></div>'
        '<div style="grid-column:1/-1;max-width:640px;margin:0 auto"><canvas id="cEnt"></canvas></div>'
        '</div></div>'
        '<div class="card"><h2>Maquileros activos (no terminados)</h2>'
        '<table><thead><tr><th>Maquilero</th><th>Ordenes</th><th>Enviadas</th><th>Entregadas</th><th>Pendientes</th></tr></thead><tbody>'
        + rows_act(activos) + "</tbody></table></div>"
        '<div class="card"><h2>Entregas esta semana</h2>'
        '<table><thead><tr><th>Maquilero</th><th>Ordenes</th><th>Piezas</th></tr></thead><tbody>'
        + rows_ent(ent_sem) + "</tbody></table></div>"
        '<div class="card"><h2>Entregas este mes</h2>'
        '<table><thead><tr><th>Maquilero</th><th>Ordenes</th><th>Piezas</th></tr></thead><tbody>'
        + rows_ent(ent_mes) + "</tbody></table></div>"
        + '<div class="card"><h2>Tiempo de tendido — parejas</h2>'
        + '<table><thead><tr><th>Pareja</th><th>Tendidos</th><th>Bloques</th><th>Metros tela</th><th>Minutos</th><th>Horas</th></tr></thead><tbody>'
        + ("".join("<tr><td><strong>%s</strong></td><td>%s</td><td>%s</td><td>%.1f</td><td>%s</td><td>%.1f</td></tr>" % (
            k, v["n"], v.get("bloques",0), v.get("metros",0), v["mins"], (v["mins"] / 60.0 if v["mins"] else 0)
          ) for k, v in tendido_prod) if tendido_prod else "<tr><td colspan=4>Sin datos de tendido</td></tr>")
        + "</tbody></table></div>"
        + '<div class="card"><h2>Tiempo de tendido — por persona</h2>'
        + '<table><thead><tr><th>Persona</th><th>Tendidos</th><th>Bloques</th><th>Metros tela</th><th>Minutos</th><th>Horas</th></tr></thead><tbody>'
        + ("".join("<tr><td><strong>%s</strong></td><td>%s</td><td>%s</td><td>%.1f</td><td>%s</td><td>%.1f</td></tr>" % (
            k, v["n"], v.get("bloques",0), v.get("metros",0), v["mins"], (v["mins"] / 60.0 if v["mins"] else 0)
          ) for k, v in tendido_pers) if tendido_pers else "<tr><td colspan=4>Sin datos</td></tr>")
        + "</tbody></table></div>"
        + '<div class="card"><h2>Metros de tela por tipo (largo x lienzos)</h2>'
        + '<p style="color:#64748b;font-size:.85rem;margin-bottom:.5rem">Formula: metros = largo del bloque × cantidad de lienzos. Se suma por tela/color.</p>'
        + '<table><thead><tr><th>Tela / Color</th><th>Bloques</th><th>Lienzos</th><th>Metros totales</th></tr></thead><tbody>'
        + ("".join("<tr><td><strong>%s</strong></td><td>%s</td><td>%.0f</td><td><strong>%.1f m</strong></td></tr>" % (
            k, v["bloques"], v.get("lienzos",0), v["metros"]
          ) for k, v in tendido_tela) if tendido_tela else "<tr><td colspan=4>Sin datos de bloques</td></tr>")
        + "</tbody></table></div>"
        + '<div class="card"><h2>Metros tendidos por dia</h2>'
        + '<table><thead><tr><th>Fecha</th><th>Tendidos</th><th>Bloques</th><th>Metros</th><th>Minutos</th></tr></thead><tbody>'
        + ("".join("<tr><td><strong>%s</strong></td><td>%s</td><td>%s</td><td><strong>%.1f m</strong></td><td>%s</td></tr>" % (
            k, v["n"], v["bloques"], v["metros"], v.get("mins",0)
          ) for k, v in tendido_dia) if tendido_dia else "<tr><td colspan=5>Sin datos</td></tr>")
        + "</tbody></table></div>"
        + chart_js
    )
    return page("Estadisticas", body, session)



@app.route("/productividad")
@login_required
@admin_gerente_required
def productividad():
    """
    TENDIDO: solo metros + horas (eficiencia), SIN piezas.
    CORTE: piezas equivalentes = piezas_cortadas x factor_modelo x factor_tipo.
    """
    periodo = (request.args.get("periodo") or "semana").strip()
    fecha_ref = (request.args.get("fecha") or now_mx().strftime("%Y-%m-%d")).strip()
    try:
        ref = datetime.strptime(fecha_ref[:10], "%Y-%m-%d").date()
    except Exception:
        ref = now_mx().date()
        fecha_ref = ref.strftime("%Y-%m-%d")

    if periodo == "dia":
        fi, ff = ref, ref
        titulo_per = "Dia " + ref.strftime("%d/%m/%Y")
    elif periodo == "mes":
        fi, ff = month_range(ref)
        titulo_per = "Mes " + ref.strftime("%m/%Y")
    else:
        periodo = "semana"
        fi, ff = week_range_lun_vie(ref)
        titulo_per = "Semana " + fi.strftime("%d/%m") + " - " + ff.strftime("%d/%m/%Y")

    fi_s, ff_s = fi.strftime("%Y-%m-%d"), ff.strftime("%Y-%m-%d")
    horas_disp = horas_laborables_rango(fi_s, ff_s)

    conn = get_db(); cur = dcur(conn)

    # --- TENDIDOS (metros + tiempo) ---
    try:
        cur.execute(
            "SELECT t.*, o.numero_orden, o.modelo, o.color, o.tipo "
            "FROM tendidos t LEFT JOIN ordenes o ON o.id = t.orden_id "
            "WHERE t.fecha_inicio IS NOT NULL AND t.fecha_inicio >= " + ph() + " AND t.fecha_inicio <= " + ph() +
            " ORDER BY t.fecha_inicio, t.id",
            (fi_s, ff_s)
        )
        tendidos = cur.fetchall() or []
    except Exception as e:
        print("prod tendidos", e)
        tendidos = []

    # --- CORTES (piezas con formula) ---
    try:
        cur.execute(
            "SELECT * FROM ordenes WHERE fecha_final_corte IS NOT NULL AND fecha_final_corte != '' "
            "AND fecha_final_corte >= " + ph() + " AND fecha_final_corte <= " + ph() +
            " ORDER BY fecha_final_corte, numero_orden",
            (fi_s, ff_s)
        )
        cortes = cur.fetchall() or []
    except Exception as e:
        print("prod cortes", e)
        cortes = []

    try:
        cur.execute(
            "SELECT * FROM ordenes WHERE fecha_tampografia IS NOT NULL AND fecha_tampografia != '' "
            "AND fecha_tampografia >= " + ph() + " AND fecha_tampografia <= " + ph(),
            (fi_s, ff_s)
        )
        tampos = cur.fetchall() or []
    except Exception:
        tampos = []
    conn.close()

    # ===== TENDIDO por persona: metros + horas (NO piezas) =====
    pers_tend = {}

    def et(p):
        if p not in pers_tend:
            pers_tend[p] = {
                "tendidos": 0, "bloques": 0, "metros": 0.0, "mins": 0,
                "ordenes": set(), "detalle": []
            }
        return pers_tend[p]

    total_mins_tend = 0
    seen_tid = set()
    for t in tendidos:
        tid = t.get("id")
        p1 = (t.get("persona1") or "").strip()
        p2 = (t.get("persona2") or "").strip()
        mins = minutos_tendido(t.get("fecha_inicio"), t.get("hora_inicio"), t.get("fecha_fin"), t.get("hora_fin"))
        bls = bloques_from_tendido(t)
        metros = sum(metros_bloque(b) for b in bls)
        n_bl = len(bls)
        oid = t.get("orden_id")
        num = t.get("numero_orden") or ("#" + str(oid or ""))
        dia = (t.get("fecha_inicio") or "")[:10]
        pair = [p for p in [p1, p2] if p]
        if tid not in seen_tid:
            seen_tid.add(tid)
            if mins:
                total_mins_tend += mins
        for p in pair:
            st = et(p)
            st["tendidos"] += 1
            st["bloques"] += n_bl
            st["metros"] += metros
            if mins and mins > 0:
                st["mins"] += mins
            if oid:
                st["ordenes"].add(oid)
            st["detalle"].append({
                "dia": dia, "orden": num, "mins": mins or 0,
                "metros": metros, "bloques": n_bl,
                "inicio": str(t.get("hora_inicio") or ""),
                "fin": str(t.get("hora_fin") or ""),
            })

    total_metros = sum(st["metros"] for st in pers_tend.values())
    lista_tend = sorted(pers_tend.items(), key=lambda x: x[1]["metros"], reverse=True)

    # ===== CORTE: piezas equivalentes con formula =====
    # Piezas se atribuyen a quienes tendieron esa orden (total equipo, no dividido)
    # Si no hay tendido, solo sale en informe de area
    pers_corte = {}
    # map orden_id -> personas del tendido
    orden_personas = {}
    for t in tendidos:
        oid = t.get("orden_id")
        if not oid:
            continue
        for p in [(t.get("persona1") or "").strip(), (t.get("persona2") or "").strip()]:
            if p:
                orden_personas.setdefault(oid, set()).add(p)

    total_pzas_raw = 0
    total_pzas_eq = 0.0
    informe_corte = []

    for c in cortes:
        oid = c.get("id")
        pzas = int(c.get("piezas_cortadas") or 0)
        modelo = c.get("modelo") or ""
        tipo = c.get("tipo") or "Programa"
        f_mod = factor_modelo(modelo)
        f_tip = factor_tipo_orden(tipo)
        pzas_eq = piezas_productividad(pzas, modelo, tipo)
        total_pzas_raw += pzas
        total_pzas_eq += pzas_eq
        informe_corte.append({
            "fecha": (c.get("fecha_final_corte") or "")[:10],
            "orden": c.get("numero_orden") or "",
            "modelo": modelo,
            "color": c.get("color") or "",
            "tipo": tipo,
            "pzas": pzas,
            "f_mod": f_mod,
            "f_tip": f_tip,
            "pzas_eq": pzas_eq,
            "id": oid,
        })
        personas = orden_personas.get(oid) or set()
        for p in personas:
            if p not in pers_corte:
                pers_corte[p] = {"ordenes": 0, "pzas_raw": 0, "pzas_eq": 0.0, "detalle": []}
            # una sola vez por orden
            ya = any(d.get("oid") == oid for d in pers_corte[p]["detalle"])
            if not ya:
                pers_corte[p]["ordenes"] += 1
                pers_corte[p]["pzas_raw"] += pzas
                pers_corte[p]["pzas_eq"] += pzas_eq
                pers_corte[p]["detalle"].append({
                    "oid": oid,
                    "fecha": (c.get("fecha_final_corte") or "")[:10],
                    "orden": c.get("numero_orden") or "",
                    "modelo": modelo,
                    "tipo": tipo,
                    "pzas": pzas,
                    "f_mod": f_mod,
                    "f_tip": f_tip,
                    "pzas_eq": pzas_eq,
                })

    lista_corte = sorted(pers_corte.items(), key=lambda x: x[1]["pzas_eq"], reverse=True)

    # Piezas por dia (raw y equiv)
    piezas_dia = {}
    for c in cortes:
        d = (c.get("fecha_final_corte") or "")[:10]
        if not d:
            continue
        piezas_dia.setdefault(d, {"ordenes": 0, "pzas": 0, "pzas_eq": 0.0})
        piezas_dia[d]["ordenes"] += 1
        pr = int(c.get("piezas_cortadas") or 0)
        piezas_dia[d]["pzas"] += pr
        piezas_dia[d]["pzas_eq"] += piezas_productividad(pr, c.get("modelo"), c.get("tipo"))
    piezas_dia_list = sorted(piezas_dia.items(), key=lambda x: x[0], reverse=True)

    # Tabs
    tabs = ""
    for key, label in [("dia", "Dia"), ("semana", "Semana"), ("mes", "Mes")]:
        cls = "btn-primary" if periodo == key else "btn-outline"
        tabs += '<a class="btn %s btn-sm" href="/productividad?periodo=%s&fecha=%s">%s</a> ' % (cls, key, fecha_ref, label)

    persona_q = (request.args.get("persona") or "").strip()

    # Tabla tendido
    rows_t = ""
    for nombre, st in lista_tend:
        horas_rep = st["mins"] / 60.0
        pct = (horas_rep / horas_disp * 100) if horas_disp > 0 else 0
        m_h = (st["metros"] / horas_rep) if horas_rep > 0 else 0
        rows_t += (
            "<tr>"
            '<td><strong><a href="/productividad?periodo=%s&fecha=%s&persona=%s#tendido">%s</a></strong></td>'
            "<td>%s</td><td>%s</td><td><strong>%.1f m</strong></td>"
            "<td>%.1f h</td><td>%.0f%%</td><td>%.1f m/h</td>"
            "</tr>"
        ) % (
            periodo, fecha_ref, nombre.replace(" ", "%20"), nombre,
            st["tendidos"], st["bloques"], st["metros"],
            horas_rep, min(pct, 999), m_h
        )
    if not rows_t:
        rows_t = '<tr><td colspan="7">Sin registros de tendido en este periodo</td></tr>'

    # Tabla corte personas
    rows_c = ""
    for nombre, st in lista_corte:
        rows_c += (
            "<tr>"
            '<td><strong><a href="/productividad?periodo=%s&fecha=%s&persona=%s#corte">%s</a></strong></td>'
            "<td>%s</td><td>%s</td><td><strong>%.0f</strong></td>"
            "</tr>"
        ) % (
            periodo, fecha_ref, nombre.replace(" ", "%20"), nombre,
            st["ordenes"], st["pzas_raw"], st["pzas_eq"]
        )
    if not rows_c:
        rows_c = '<tr><td colspan="4">Sin cortes asociados a personal de tendido en el periodo</td></tr>'

    # Detalle persona
    detalle_html = ""
    if persona_q:
        det_t = ""
        if persona_q in pers_tend:
            st = pers_tend[persona_q]
            drows = ""
            for d in sorted(st["detalle"], key=lambda x: x["dia"], reverse=True):
                drows += "<tr><td>%s</td><td>%s</td><td>%s</td><td>%.1f m</td><td>%s min</td></tr>" % (
                    d["dia"], d["orden"], d["bloques"], d["metros"], d["mins"]
                )
            det_t = (
                '<div class="card" id="tendido"><h2>Tendido — ' + persona_q + '</h2>'
                '<p>Metros: <strong>%.1f m</strong> · Horas: <strong>%.1f h</strong> · Tendidos: %s</p>'
                '<table><thead><tr><th>Fecha</th><th>Orden</th><th>Bloques</th><th>Metros</th><th>Minutos lab.</th></tr></thead>'
                '<tbody>%s</tbody></table></div>'
            ) % (st["metros"], st["mins"]/60.0, st["tendidos"], drows or "<tr><td colspan=5>—</td></tr>")
        det_c = ""
        if persona_q in pers_corte:
            st = pers_corte[persona_q]
            drows = ""
            for d in st["detalle"]:
                drows += (
                    "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                    "<td>%s</td><td>%.1f × %.1f</td><td><strong>%.0f</strong></td></tr>"
                ) % (
                    d["fecha"], d["orden"], d["modelo"], d["tipo"],
                    d["pzas"], d["f_mod"], d["f_tip"], d["pzas_eq"]
                )
            det_c = (
                '<div class="card" id="corte"><h2>Corte (piezas equivalentes) — ' + persona_q + '</h2>'
                '<p>Formula: <code>piezas × factor_modelo × factor_tipo</code></p>'
                '<p>Piezas reales: <strong>%s</strong> · Equivalentes: <strong>%.0f</strong></p>'
                '<table><thead><tr><th>Fecha</th><th>Orden</th><th>Modelo</th><th>Tipo</th>'
                '<th>Piezas</th><th>Factores</th><th>Equiv.</th></tr></thead>'
                '<tbody>%s</tbody></table></div>'
            ) % (st["pzas_raw"], st["pzas_eq"], drows)
        detalle_html = det_t + det_c
        if detalle_html:
            detalle_html += (
                '<p><a href="/productividad?periodo=%s&fecha=%s" class="btn btn-outline btn-sm">Cerrar detalle</a></p>'
                % (periodo, fecha_ref)
            )

    # Informe corte ordenes
    ord_rows = ""
    for c in informe_corte:
        ord_rows += (
            "<tr><td>%s</td><td><strong>%s</strong></td><td>%s</td><td>%s</td><td>%s</td>"
            "<td>%s</td><td>%.1f × %.1f</td><td><strong>%.0f</strong></td>"
            '<td><a href="/orden/%s" class="btn btn-outline btn-sm">Ver</a></td></tr>'
        ) % (
            c["fecha"], c["orden"], c["modelo"], c["color"], c["tipo"],
            c["pzas"], c["f_mod"], c["f_tip"], c["pzas_eq"], c["id"]
        )
    if not ord_rows:
        ord_rows = "<tr><td colspan=9>Sin ordenes cortadas en el periodo</td></tr>"

    pd_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td><strong>%.0f</strong></td></tr>" % (
            d, v["ordenes"], v["pzas"], v["pzas_eq"]
        ) for d, v in piezas_dia_list
    ) or "<tr><td colspan=4>Sin datos</td></tr>"

    # --- Resumen anual mes a mes (solo si periodo=anio) ---
    html_anio = ""
    if periodo == "anio":
        meses_es = {1:"Ene",2:"Feb",3:"Mar",4:"Abr",5:"May",6:"Jun",
                    7:"Jul",8:"Ago",9:"Sep",10:"Oct",11:"Nov",12:"Dic"}
        # tendido metros y mins por mes
        met_mes = {m: 0.0 for m in range(1, 13)}
        min_mes = {m: 0 for m in range(1, 13)}
        for t in tendidos:
            try:
                d = datetime.strptime((t.get("fecha_inicio") or "")[:10], "%Y-%m-%d").date()
            except Exception:
                continue
            if d.year != ref.year:
                continue
            met_mes[d.month] += total_metros_tendido(t)
            mins = minutos_tendido(t.get("fecha_inicio"), t.get("hora_inicio"), t.get("fecha_fin"), t.get("hora_fin"))
            if mins:
                min_mes[d.month] += mins
        # corte por mes
        pzas_mes = {m: 0 for m in range(1, 13)}
        peq_mes = {m: 0.0 for m in range(1, 13)}
        ord_mes = {m: 0 for m in range(1, 13)}
        for c in cortes:
            try:
                d = datetime.strptime((c.get("fecha_final_corte") or "")[:10], "%Y-%m-%d").date()
            except Exception:
                continue
            if d.year != ref.year:
                continue
            pr = int(c.get("piezas_cortadas") or 0)
            pzas_mes[d.month] += pr
            peq_mes[d.month] += piezas_productividad(pr, c.get("modelo"), c.get("tipo"))
            ord_mes[d.month] += 1
        rows_a = ""
        labels = []
        data_pzas = []
        data_eq = []
        data_met = []
        tot_p = tot_e = tot_o = 0
        tot_m = 0.0
        for m in range(1, 13):
            labels.append(meses_es[m])
            data_pzas.append(pzas_mes[m])
            data_eq.append(round(peq_mes[m], 1))
            data_met.append(round(met_mes[m], 1))
            h = min_mes[m] / 60.0
            rows_a += (
                "<tr><td><strong>%s</strong></td>"
                "<td>%s</td><td>%s</td><td><strong>%.0f</strong></td>"
                "<td>%.1f m</td><td>%.1f h</td></tr>"
            ) % (meses_es[m], ord_mes[m], pzas_mes[m], peq_mes[m], met_mes[m], h)
            tot_p += pzas_mes[m]
            tot_e += peq_mes[m]
            tot_o += ord_mes[m]
            tot_m += met_mes[m]
        rows_a += (
            "<tr style='background:#f1f5f9;font-weight:700'>"
            "<td>TOTAL %s</td><td>%s</td><td>%s</td><td>%.0f</td><td>%.1f m</td><td></td></tr>"
        ) % (ref.year, tot_o, tot_p, tot_e, tot_m)
        html_anio = (
            '<div class="card"><h2>Año %s — mes a mes</h2>'
            '<p style="font-size:.82rem;color:#64748b;margin-bottom:.5rem">'
            'Flujo de trabajo del año: ordenes y piezas de corte, metros de tendido.</p>'
            '<canvas id="chartProdAnio" height="110"></canvas>'
            '<table style="font-size:.82rem;margin-top:.8rem"><thead><tr>'
            '<th>Mes</th><th>Ordenes corte</th><th>Piezas</th><th>Piezas equiv.</th>'
            '<th>Metros tendido</th><th>Horas tendido</th>'
            '</tr></thead><tbody>%s</tbody></table></div>'
            '<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>'
            '<script>'
            'const cA=document.getElementById("chartProdAnio");'
            'if(cA){new Chart(cA,{type:"bar",data:{labels:%s,datasets:['
            '{label:"Piezas cortadas",data:%s,backgroundColor:"#3b82f6"},'
            '{label:"Piezas equiv.",data:%s,backgroundColor:"#93c5fd"},'
            '{label:"Metros tendido",data:%s,type:"line",borderColor:"#d97706",tension:.3,yAxisID:"y1"}'
            ']},options:{responsive:true,interaction:{mode:"index",intersect:false},'
            'scales:{y:{position:"left",title:{display:true,text:"Piezas"}},'
            'y1:{position:"right",grid:{drawOnChartArea:false},title:{display:true,text:"Metros"}}}'
            '}});}'
            '</script>'
        ) % (
            ref.year, rows_a,
            json.dumps(labels),
            json.dumps(data_pzas),
            json.dumps(data_eq),
            json.dumps(data_met),
        )

    body = (
        '<div class="card">'
        '<h1>Productividad</h1>'
        '<p style="color:#64748b;margin-bottom:.6rem">Tendido = metros y tiempo. Corte = piezas con formula de equivalencia.</p>'
        '<div style="display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin-bottom:.6rem">' + tabs +
        '<form method="GET" style="display:inline-flex;gap:.4rem;align-items:center;margin-left:.4rem">'
        '<input type="hidden" name="periodo" value="' + periodo + '">'
        '<input type="date" name="fecha" value="' + fecha_ref + '" style="margin:0;width:auto">'
        '<button type="submit" class="btn btn-outline btn-sm">Ver</button></form></div>'
        '<p><strong>' + titulo_per + '</strong> · Jornada disponible: <strong>%.1f h</strong></p></div>'
        % horas_disp
        +
        # KPIs
        '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:.75rem;margin-bottom:1rem">'
        '<div class="card" style="margin:0;text-align:center;padding:1rem">'
        '<div style="font-size:1.5rem;font-weight:700;color:#0f2744">%.1f m</div>'
        '<div style="font-size:.75rem;color:#64748b;text-transform:uppercase">Metros tendidos</div></div>'
        '<div class="card" style="margin:0;text-align:center;padding:1rem">'
        '<div style="font-size:1.5rem;font-weight:700;color:#0f2744">%.1f h</div>'
        '<div style="font-size:.75rem;color:#64748b;text-transform:uppercase">Horas tendido</div></div>'
        '<div class="card" style="margin:0;text-align:center;padding:1rem">'
        '<div style="font-size:1.5rem;font-weight:700;color:#0f2744">%s</div>'
        '<div style="font-size:.75rem;color:#64748b;text-transform:uppercase">Ordenes cortadas</div></div>'
        '<div class="card" style="margin:0;text-align:center;padding:1rem">'
        '<div style="font-size:1.5rem;font-weight:700;color:#0f2744">%.0f</div>'
        '<div style="font-size:.75rem;color:#64748b;text-transform:uppercase">Piezas equiv. corte</div></div>'
        '</div>'
        % (total_metros, total_mins_tend/60.0, len(cortes), total_pzas_eq)
        +
        # TENDIDO section
        '<div class="card">'
        '<h2>1. Tendido — metros y tiempo</h2>'
        '<p style="font-size:.82rem;color:#64748b;margin-bottom:.6rem">'
        'Sin piezas. Eficiencia = metros / hora laboral. Horas solo dentro de jornada (sin noche ni comida).</p>'
        '<table><thead><tr>'
        '<th>Persona</th><th>Tendidos</th><th>Bloques</th><th>Metros</th>'
        '<th>Horas</th><th>% jornada</th><th>m/h</th>'
        '</tr></thead><tbody>' + rows_t + '</tbody></table></div>'
        +
        # CORTE section
        '<div class="card">'
        '<h2>2. Corte — piezas equivalentes</h2>'
        '<p style="font-size:.82rem;color:#64748b;margin-bottom:.4rem">'
        '<strong>Formula:</strong> piezas_cortadas × factor_modelo × factor_tipo</p>'
        '<p style="font-size:.78rem;color:#64748b;margin-bottom:.6rem">'
        'Tipo: Especial ×2 · Programa ×1 &nbsp;|&nbsp; '
        'Modelo: Pijama ×2 · Bata ×1.5 · Pantalon/Filipina ×1 · Gorro/Bolsa ×0.5<br>'
        'Ejemplo: especial + pijama + 50 pzas = 50 × 2 × 2 = <strong>200</strong></p>'
        '<table><thead><tr>'
        '<th>Persona</th><th>Ordenes</th><th>Piezas reales</th><th>Piezas equivalentes</th>'
        '</tr></thead><tbody>' + rows_c + '</tbody></table>'
        '<p style="font-size:.75rem;color:#94a3b8;margin-top:.5rem">'
        'Se asigna el total del equipo a cada persona del tendido de esa orden (no se divide).</p></div>'
        +
        detalle_html
        +
        '<div class="card">'
        '<h2>Piezas de corte por dia</h2>'
        '<table><thead><tr><th>Fecha</th><th>Ordenes</th><th>Piezas reales</th><th>Equivalentes</th></tr></thead>'
        '<tbody>' + pd_rows + '</tbody></table></div>'
        +
        '<div class="card">'
        '<h2>Informe de ordenes cortadas</h2>'
        '<table style="font-size:.8rem"><thead><tr>'
        '<th>Fecha</th><th>Orden</th><th>Modelo</th><th>Color</th><th>Tipo</th>'
        '<th>Piezas</th><th>Factores</th><th>Equiv.</th><th></th>'
        '</tr></thead><tbody>' + ord_rows + '</tbody></table></div>'
        + html_anio
    )
    return page("Productividad", body, session)


@app.route("/checklist/confirmar/<int:orden_id>", methods=["POST"])
@login_required
def checklist_confirmar(orden_id):
    if not can_edit_checklist_aduana():
        return page("No autorizado", '<div class="alert alert-err">No tienes permiso para confirmar checklist.</div>'
                    '<a href="/checklist" class="btn btn-outline">Volver</a>', session)
    # Si ya esta cerrada, solo admin/gerente pueden volver a tocar
    conn0 = get_db(); cur0 = dcur(conn0)
    cur0.execute("SELECT * FROM ordenes WHERE id=" + ph(), (orden_id,))
    o0 = cur0.fetchone(); conn0.close()
    if orden_cerrada_por_aduana(o0) and not is_admin_or_gerente():
        return page("Orden cerrada",
            '<div class="alert alert-err">Esta orden ya fue confirmada y cerrada. Solo Gerente o Admin pueden modificarla.</div>'
            '<a href="/checklist" class="btn btn-outline">Volver al checklist</a>', session)
    user = session.get("nombre") or session.get("usuario")
    muestra = request.form.get("muestra_maestra", "No")
    entrega_ok = request.form.get("aduana_entrega_ok", "No")
    fecha_ent = request.form.get("aduana_fecha_entrega", "").strip()
    pasos_ok = request.form.get("aduana_pasos_ok", "No")
    obs = request.form.get("aduana_obs", "").strip()
    if entrega_ok == "Si" and not fecha_ent:
        fecha_ent = now_mx().strftime("%Y-%m-%d")
    conn = get_db(); cur = conn.cursor()
    try:
        if USE_POSTGRES:
            for sql in [
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS muestra_maestra TEXT DEFAULT 'No'",
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS aduana_entrega_ok TEXT DEFAULT 'No'",
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS aduana_fecha_entrega TEXT",
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS aduana_pasos_ok TEXT DEFAULT 'No'",
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS aduana_usuario TEXT",
                "ALTER TABLE ordenes ADD COLUMN IF NOT EXISTS aduana_obs TEXT",
            ]:
                try:
                    cur.execute(sql)
                except Exception:
                    pass
            cur.execute("""UPDATE ordenes SET muestra_maestra=%s, aduana_entrega_ok=%s, aduana_fecha_entrega=%s,
                aduana_pasos_ok=%s, aduana_usuario=%s, aduana_obs=%s WHERE id=%s""",
                (muestra, entrega_ok, fecha_ent or None, pasos_ok, user, obs, orden_id))
            if str(entrega_ok).lower() in ("si", "sí", "yes") and str(pasos_ok).lower() in ("si", "sí", "yes"):
                if not fecha_ent:
                    fecha_ent = now_mx().strftime("%Y-%m-%d")
                cur.execute("""UPDATE ordenes SET ubicacion=%s, estado_actual=%s,
                    fecha_salida_maquila=CASE WHEN fecha_salida_maquila IS NULL OR fecha_salida_maquila='' THEN %s ELSE fecha_salida_maquila END,
                    aduana_fecha_entrega=%s WHERE id=%s""",
                    ("Maquila", "Enviado_Maquila", fecha_ent, fecha_ent, orden_id))
        else:
            for col in ["muestra_maestra", "aduana_entrega_ok", "aduana_fecha_entrega", "aduana_pasos_ok", "aduana_usuario", "aduana_obs"]:
                try:
                    cur.execute("ALTER TABLE ordenes ADD COLUMN %s TEXT" % col)
                except Exception:
                    pass
            cur.execute("""UPDATE ordenes SET muestra_maestra=?, aduana_entrega_ok=?, aduana_fecha_entrega=?,
                aduana_pasos_ok=?, aduana_usuario=?, aduana_obs=? WHERE id=?""",
                (muestra, entrega_ok, fecha_ent or None, pasos_ok, user, obs, orden_id))
            if str(entrega_ok).lower() in ("si", "sí", "yes") and str(pasos_ok).lower() in ("si", "sí", "yes"):
                if not fecha_ent:
                    fecha_ent = now_mx().strftime("%Y-%m-%d")
                cur.execute("SELECT fecha_salida_maquila FROM ordenes WHERE id=?", (orden_id,))
                row = cur.fetchone()
                fs = (row[0] if row and not isinstance(row, dict) else (row.get("fecha_salida_maquila") if row else None))
                if not fs:
                    cur.execute("UPDATE ordenes SET fecha_salida_maquila=? WHERE id=?", (fecha_ent, orden_id))
                cur.execute("UPDATE ordenes SET ubicacion=?, estado_actual=?, aduana_fecha_entrega=? WHERE id=?",
                            ("Maquila", "Enviado_Maquila", fecha_ent, orden_id))
        conn.commit()
        try:
            cur2 = dcur(conn) if False else None
        except Exception:
            pass
        # notificacion
        try:
            conn2 = get_db(); cur2 = dcur(conn2)
            cur2.execute("SELECT numero_orden FROM ordenes WHERE id=" + ph(), (orden_id,))
            row = cur2.fetchone()
            num = row["numero_orden"] if row and isinstance(row, dict) else (row[0] if row else orden_id)
            conn2.close()
            msg_n = "Aduana confirmo checklist"
            if str(entrega_ok).lower() in ("si", "sí", "yes") and str(pasos_ok).lower() in ("si", "sí", "yes"):
                msg_n = "Aduana confirmo entrega completa → ENVIADO a maquila"
            crear_notificacion(orden_id, num, msg_n)
        except Exception as e:
            print("notif aduana", e)
    except Exception as e:
        conn.rollback()
        conn.close()
        return page("Error", '<div class="alert alert-err">' + str(e) + '</div><a href="/checklist" class="btn btn-outline">Volver</a>', session)
    conn.close()
    ref = request.form.get("redirect") or request.referrer or "/checklist"
    return redirect(ref)


@app.route("/checklist")
@login_required
def checklist():
    """Checklist de procesos; filtro por estado y por fecha de agenda (salida a maquila)."""
    filtro = (request.args.get("filtro") or "pendientes").strip()
    q = (request.args.get("q") or "").strip()
    fecha_agenda = (request.args.get("fecha_agenda") or "").strip()  # YYYY-MM-DD or vacio = todas
    vista_agenda = (request.args.get("vista") or "").strip()  # hoy | manana | 7dias | vacio

    hoy = now_mx().date()
    trad = {
        "Monday": "Lunes", "Tuesday": "Martes", "Wednesday": "Miercoles",
        "Thursday": "Jueves", "Friday": "Viernes", "Saturday": "Sabado", "Sunday": "Domingo"
    }

    # Resolver rango / fecha desde vista rapida
    fechas_set = None  # None = no filtrar por agenda; set de strings YYYY-MM-DD
    if vista_agenda == "hoy":
        fecha_agenda = hoy.strftime("%Y-%m-%d")
        fechas_set = {fecha_agenda}
    elif vista_agenda == "manana":
        man = hoy + timedelta(days=1)
        fecha_agenda = man.strftime("%Y-%m-%d")
        fechas_set = {fecha_agenda}
    elif vista_agenda == "7dias":
        fechas_set = {(hoy + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(8)}
        fecha_agenda = ""
    elif fecha_agenda:
        fechas_set = {fecha_agenda[:10]}

    conn = get_db(); cur = dcur(conn)
    ordenes = []
    try:
        cur.execute("SELECT * FROM ordenes ORDER BY id DESC LIMIT 800")
        ordenes = cur.fetchall() or []
        if fechas_set:
            ordenes = [o for o in ordenes if (str(o.get("fecha_salida_maquila") or "")[:10] in fechas_set)]
    except Exception as e:
        print("checklist ordenes", e)
        ordenes = []

    tend_map = {}
    try:
        cur.execute("SELECT * FROM tendidos ORDER BY id")
        for t in (cur.fetchall() or []):
            oid = t.get("orden_id")
            if oid is not None:
                tend_map.setdefault(oid, []).append(t)
    except Exception as e:
        print("checklist tendidos", e)
    conn.close()

    def ok_icon(yes):
        return '<span style="color:#059669;font-weight:700">✓</span>' if yes else '<span style="color:#cbd5e1">○</span>'

    def fmt_fecha(*vals):
        for v in vals:
            if v:
                s = str(v).strip()[:16]
                if s:
                    return s
        return "—"

    rows = ""
    n_pend = n_ok = n_all = 0
    for o in ordenes:
        oid = o.get("id")
        num = o.get("numero_orden") or ""
        modelo = o.get("modelo") or "—"
        color = o.get("color") or "—"
        maq = o.get("maquilero") or "—"
        f_sal_raw = (o.get("fecha_salida_maquila") or "").strip()[:10]

        if fechas_set and f_sal_raw not in fechas_set:
            continue

        if q:
            blob = (" ".join([str(num), str(modelo), str(color), str(maq), f_sal_raw])).lower()
            if q.lower() not in blob:
                continue

        ts = tend_map.get(oid) or []
        tiene_tendido = len(ts) > 0
        tendido_completo = any((t.get("fecha_fin") and t.get("hora_fin")) for t in ts)
        f_tend = "—"
        if ts:
            t0 = ts[0]
            f_tend = fmt_fecha((str(t0.get("fecha_inicio") or "")[:10] + " " + str(t0.get("hora_inicio") or "")).strip())
            if tendido_completo:
                for t in reversed(ts):
                    if t.get("fecha_fin") and t.get("hora_fin"):
                        f_tend = fmt_fecha(str(t.get("fecha_inicio") or "")[:10] + " " + str(t.get("hora_inicio") or "")) + " → " + fmt_fecha(str(t.get("fecha_fin") or "")[:10] + " " + str(t.get("hora_fin") or ""))
                        break

        p_cort = int(o.get("piezas_cortadas") or 0)
        f_fin_c = (o.get("fecha_final_corte") or "").strip()
        f_ini_c = (o.get("fecha_inicio_corte") or "").strip()
        corte_ok = bool(f_fin_c) or p_cort > 0
        f_corte = fmt_fecha(f_fin_c, f_ini_c)
        if f_ini_c and f_fin_c and f_ini_c != f_fin_c:
            f_corte = f_ini_c + " → " + f_fin_c

        hab = (o.get("habilitado_estado") or "").strip()
        hab_ok = hab.lower() in ("completo", "parcial", "si", "sí") or bool(hab)
        f_hab = hab + ((" · " + str(o.get("habilitado_usuario") or "")) if o.get("habilitado_usuario") else "") if hab else "—"

        tamp = (o.get("tampografia_lista") or "").strip()
        f_tamp = (o.get("fecha_tampografia") or "").strip()
        tamp_ok = tamp.lower() in ("si", "sí", "yes", "lista", "completo") or bool(f_tamp)
        f_tamp_show = fmt_fecha(f_tamp) if f_tamp else (("Lista" if tamp_ok else "—") if tamp else "—")

        f_sal = (o.get("fecha_salida_maquila") or "").strip()
        ubi = (o.get("ubicacion") or "Taller")
        enviado = (o.get("estado_actual") or "") in ("Enviado_Maquila", "Entregado_Parcial", "Terminado") or ubi == "Maquila"
        salida_ok = enviado and bool(f_sal or maq != "—")
        prog_ok = bool(maq != "—" and f_sal)
        f_salida = fmt_fecha(f_sal)
        if maq != "—":
            f_salida = (f_salida if f_salida != "—" else "Programado") + " · " + maq

        
        # Aduana / muestra maestra
        muestra = (o.get("muestra_maestra") or "No").strip()
        muestra_ok = muestra.lower() in ("si", "sí", "yes")
        adu_ent = (o.get("aduana_entrega_ok") or "No").strip()
        adu_ent_ok = adu_ent.lower() in ("si", "sí", "yes")
        adu_pasos = (o.get("aduana_pasos_ok") or "No").strip()
        adu_pasos_ok = adu_pasos.lower() in ("si", "sí", "yes")
        adu_fecha = (o.get("aduana_fecha_entrega") or "").strip()
        adu_user = (o.get("aduana_usuario") or "").strip()
        adu_obs = (o.get("aduana_obs") or "").strip()
        f_muestra = "Si · lleva muestra" if muestra_ok else "No"
        f_aduana = ""
        if adu_ent_ok:
            f_aduana += "Entregado"
            if adu_fecha:
                f_aduana += " " + adu_fecha
        else:
            f_aduana += "Sin entrega"
        if adu_pasos_ok:
            f_aduana += " · Pasos OK"
        if adu_user:
            f_aduana += " · " + adu_user
        # Formulario aduana
        form_adu = ""
        cerrada_ord = orden_cerrada_por_aduana(o)
        if cerrada_ord and not is_admin_or_gerente():
            form_adu = (
                '<div style="margin-top:.35rem;padding:.4rem;background:#ecfdf5;border-radius:8px;font-size:.75rem;color:#065f46">'
                '<strong>✓ Envio COMPLETADO</strong><br>Orden cerrada por Aduana'
                + ((" · " + adu_fecha) if adu_fecha else "")
                + ((" · " + adu_user) if adu_user else "")
                + "</div>"
            )
        elif can_edit_checklist_aduana():
            qs = request.query_string.decode() if request.query_string else ""
            redir = "/checklist" + (("?" + qs) if qs else "")
            form_adu = (
                '<form method="POST" action="/checklist/confirmar/%s" style="margin-top:.35rem;text-align:left;font-size:.72rem">'
                '<input type="hidden" name="redirect" value="%s">'
                '<label style="font-size:.7rem">Muestra maestra</label>'
                '<select name="muestra_maestra" style="margin-bottom:.25rem;padding:.2rem;font-size:.72rem">'
                '<option value="No"%s>No</option><option value="Si"%s>Si, se lleva</option></select>'
                '<label style="font-size:.7rem">Entregado a maquilero</label>'
                '<select name="aduana_entrega_ok" style="margin-bottom:.25rem;padding:.2rem;font-size:.72rem">'
                '<option value="No"%s>No</option><option value="Si"%s>Si</option></select>'
                '<label style="font-size:.7rem">Fecha entrega</label>'
                '<input type="date" name="aduana_fecha_entrega" value="%s" style="margin-bottom:.25rem;padding:.2rem;font-size:.72rem">'
                '<label style="font-size:.7rem">Todos los pasos OK</label>'
                '<select name="aduana_pasos_ok" style="margin-bottom:.25rem;padding:.2rem;font-size:.72rem">'
                '<option value="No"%s>No</option><option value="Si"%s>Si</option></select>'
                '<input name="aduana_obs" value="%s" placeholder="Obs." style="margin-bottom:.25rem;padding:.2rem;font-size:.72rem">'
                '<button type="submit" class="btn btn-primary btn-sm" style="font-size:.7rem;padding:.2rem .45rem">Confirmar</button></form>'
            ) % (
                oid, redir,
                "" if muestra_ok else " selected", " selected" if muestra_ok else "",
                "" if adu_ent_ok else " selected", " selected" if adu_ent_ok else "",
                adu_fecha,
                "" if adu_pasos_ok else " selected", " selected" if adu_pasos_ok else "",
                adu_obs.replace('"', "&quot;"),
            )

        checks = [corte_ok, hab_ok, tamp_ok, prog_ok]
        if tiene_tendido:
            checks.insert(0, tendido_completo)
        else:
            checks.insert(0, True)
        completo = all(checks)
        n_all += 1
        if completo:
            n_ok += 1
        else:
            n_pend += 1

        if filtro == "pendientes" and completo:
            continue
        if filtro == "completas" and not completo:
            continue

        cerrada_ord = orden_cerrada_por_aduana(o)
        if cerrada_ord or (adu_ent_ok and adu_pasos_ok):
            estado_row = '<span class="badge badge-ok">Envio a maquila COMPLETADO</span>'
        elif completo:
            estado_row = '<span class="badge badge-ok">Listo entrega</span>'
        else:
            estado_row = '<span class="badge badge-pend">Pendiente</span>'
        agenda_badge = ""
        if f_sal_raw:
            try:
                fd = datetime.strptime(f_sal_raw, "%Y-%m-%d").date()
                nom = trad.get(fd.strftime("%A"), fd.strftime("%A"))
                if fd == hoy:
                    agenda_badge = ' <span class="badge badge-info">HOY</span>'
                elif fd == hoy + timedelta(days=1):
                    agenda_badge = ' <span class="badge badge-warn">MANANA</span>'
            except Exception:
                nom = ""
            agenda_badge = (agenda_badge or "") + (' <small style="color:#64748b">' + f_sal_raw + "</small>")

        rows += (
            "<tr>"
            '<td><strong><a href="/orden/%s">%s</a></strong>%s</td>'
            "<td>%s<br><small style='color:#64748b'>%s</small></td>"
            "<td>%s</td>"
            "<td style='text-align:center'>%s<br><small>%s</small></td>"
            "<td style='text-align:center'>%s<br><small>%s</small></td>"
            "<td style='text-align:center'>%s<br><small>%s</small></td>"
            "<td style='text-align:center'>%s<br><small>%s</small></td>"
            "<td style='text-align:center'>%s<br><small>%s</small></td>"
            "<td style='text-align:center'>%s<br><small>%s</small></td>"
            "<td style='text-align:center;min-width:140px'>%s<br><small>%s</small></td>"
            "<td>%s</td>"
            "</tr>"
        ) % (
            oid, num, agenda_badge,
            modelo, color,
            maq if maq != "—" else "<span style='color:#94a3b8'>—</span>",
            ok_icon(tendido_completo if tiene_tendido else False) if tiene_tendido else '<span style="color:#94a3b8">—</span>',
            f_tend if tiene_tendido else "Sin registro",
            ok_icon(corte_ok), f_corte + ((" · %s pzas" % p_cort) if p_cort else ""),
            ok_icon(hab_ok), f_hab,
            ok_icon(tamp_ok), f_tamp_show,
            ok_icon(salida_ok or prog_ok), f_salida,
            ok_icon(muestra_ok), f_muestra,
            ok_icon(adu_ent_ok and adu_pasos_ok), f_aduana + form_adu,
            estado_row,
        )

    # Tabs estado
    qs_base = "&fecha_agenda=" + (fecha_agenda or "") + "&vista=" + (vista_agenda or "") + "&q=" + q
    tabs = ""
    for key, label in [("pendientes", "Pendientes"), ("completas", "Listas entrega"), ("todas", "Todas")]:
        cls = "btn-primary" if filtro == key else "btn-outline"
        tabs += '<a class="btn %s btn-sm" href="/checklist?filtro=%s%s">%s</a> ' % (cls, key, qs_base, label)

    # Tabs agenda
    def abtn(vista, label, active):
        cls = "btn-primary" if active else "btn-outline"
        return '<a class="btn %s btn-sm" href="/checklist?filtro=%s&vista=%s&q=%s">%s</a> ' % (cls, filtro, vista, q, label)

    agenda_tabs = (
        abtn("", "Toda la agenda", not vista_agenda and not fecha_agenda)
        + abtn("hoy", "Hoy en agenda", vista_agenda == "hoy")
        + abtn("manana", "Manana", vista_agenda == "manana")
        + abtn("7dias", "Proximos 7 dias", vista_agenda == "7dias")
    )

    # Mini calendario proximos 7 dias con conteo
    mini = ""
    # need counts - simple from ordenes all with fecha
    conn2 = get_db(); cur2 = dcur(conn2)
    try:
        cur2.execute("SELECT fecha_salida_maquila FROM ordenes WHERE fecha_salida_maquila IS NOT NULL AND fecha_salida_maquila != ''")
        all_f = cur2.fetchall() or []
    except Exception:
        all_f = []
    conn2.close()
    count_by = {}
    for r in all_f:
        fs = (r.get("fecha_salida_maquila") if isinstance(r, dict) else r[0]) or ""
        fs = str(fs)[:10]
        if fs:
            count_by[fs] = count_by.get(fs, 0) + 1

    for i in range(8):
        d = hoy + timedelta(days=i)
        ds = d.strftime("%Y-%m-%d")
        n = count_by.get(ds, 0)
        nom = trad.get(d.strftime("%A"), "")[:3]
        active = (fecha_agenda == ds) or (vista_agenda == "hoy" and i == 0) or (vista_agenda == "manana" and i == 1)
        border = "border:2px solid #3b82f6;" if active else "border:1px solid #e2e8f0;"
        mini += (
            '<a href="/checklist?filtro=%s&fecha_agenda=%s&q=%s" style="display:inline-block;text-align:center;padding:.45rem .55rem;margin:.2rem;border-radius:8px;text-decoration:none;color:#1e293b;background:#fff;%s min-width:64px">'
            '<div style="font-size:.7rem;color:#64748b">%s</div>'
            '<div style="font-weight:700">%s</div>'
            '<div style="font-size:.72rem;color:%s">%s ord</div></a>'
        ) % (filtro, ds, q, border, nom, d.strftime("%d/%m"), "#059669" if n else "#94a3b8", n)

    titulo_agenda = "Todas las ordenes"
    if vista_agenda == "hoy" or fecha_agenda == hoy.strftime("%Y-%m-%d"):
        titulo_agenda = "Programadas para HOY (" + hoy.strftime("%d/%m/%Y") + ")"
    elif vista_agenda == "manana":
        titulo_agenda = "Programadas para manana"
    elif vista_agenda == "7dias":
        titulo_agenda = "Programadas en los proximos 7 dias"
    elif fecha_agenda:
        titulo_agenda = "Programadas el " + fecha_agenda

    body = (
        '<div class="card"><h1>Checklist de procesos</h1>'
        '<p style="color:#64748b">Filtra por lo programado en la <a href="/agenda">Agenda</a> (fecha de salida a maquila) '
        'y confirma tendido, corte, habilitado, tampografia y salida.</p>'
        '<div style="margin:.5rem 0"><strong>Por estado:</strong> ' + tabs + "</div>"
        '<div style="margin:.5rem 0"><strong>Por agenda:</strong> ' + agenda_tabs + "</div>"
        '<div style="margin:.6rem 0">' + mini + "</div>"
        '<form method="GET" style="display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;margin-top:.5rem">'
        '<input type="hidden" name="filtro" value="' + filtro + '">'
        '<label style="margin:0">Fecha agenda</label>'
        '<input type="date" name="fecha_agenda" value="' + (fecha_agenda or "") + '" style="margin:0;width:auto">'
        '<input name="q" value="' + q + '" placeholder="Orden, modelo, maquilero" style="margin:0;min-width:160px">'
        '<button type="submit" class="btn btn-primary btn-sm">Filtrar</button> '
        '<a href="/checklist" class="btn btn-outline btn-sm">Limpiar</a></form>'
        '<p style="margin-top:.7rem"><strong>' + titulo_agenda + '</strong> · '
        'Pendientes: <strong>%s</strong> · Listas: <strong>%s</strong> · En vista: <strong>%s</strong></p></div>'
        % (n_pend, n_ok, n_all)
        +
        '<div class="card" style="overflow-x:auto">'
        '<table style="font-size:.8rem"><thead><tr>'
        '<th>Orden / Fecha agenda</th><th>Modelo / Color</th><th>Maquilero</th>'
        '<th>Tendido</th><th>Corte</th><th>Habilitado</th><th>Tampografia</th><th>Salida maquila</th><th>Muestra maestra</th><th>Aduana</th><th>Estado</th>'
        '</tr></thead><tbody>'
        + (rows or '<tr><td colspan="11">No hay ordenes programadas con este filtro. Revisa la Agenda o limpia el filtro de fecha.</td></tr>')
        + '</tbody></table>'
        '<p style="font-size:.78rem;color:#64748b;margin-top:.8rem">'
        '✓ = listo · ○ = pendiente · La fecha de agenda es la <strong>fecha de salida a maquila</strong> programada.</p></div>'
    )
    return page("Checklist", body, session)



@app.route("/analisis-tiempos")
@login_required
def analisis_tiempos():
    """Lead time por orden y maquilero, tiempos por proceso y mudas (esperas). Zona CDMX."""
    conn = get_db(); cur = dcur(conn)
    cur.execute("SELECT * FROM ordenes ORDER BY id DESC LIMIT 400")
    ordenes = [dict(r) if not isinstance(r, dict) else r for r in cur.fetchall()]
    # tendidos min/max por orden
    tend_map = {}
    try:
        cur.execute("SELECT orden_id, MIN(fecha_inicio) as fi, MIN(hora_inicio) as hi, MAX(fecha_fin) as ff, MAX(hora_fin) as hf FROM tendidos GROUP BY orden_id")
        for r in cur.fetchall():
            rd = dict(r) if not isinstance(r, dict) else r
            tend_map[rd.get("orden_id")] = rd
    except Exception:
        pass
    conn.close()

    def parse_d(s):
        if not s:
            return None
        try:
            return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
        except Exception:
            return None

    def dias_entre(a, b):
        da, db = parse_d(a), parse_d(b)
        if not da or not db:
            return None
        return (db - da).days

    filas = []
    por_maq = {}
    mudas_total = 0
    for o in ordenes:
        oid = o.get("id")
        num = o.get("numero_orden") or str(oid)
        modelo = o.get("modelo") or "-"
        color = o.get("color") or ""
        maq = o.get("maquilero") or "(sin asignar)"
        pzas = int(o.get("piezas_cortadas") or o.get("piezas_programadas") or 0)

        t = tend_map.get(oid) or {}
        f_tend_ini = t.get("fi")
        f_corte_ini = o.get("fecha_inicio_corte")
        f_corte_fin = o.get("fecha_final_corte")
        f_tamp = o.get("fecha_tampografia")
        f_sal = o.get("fecha_salida_maquila")
        f_ent_prog = o.get("fecha_entrega_programada")
        f_ent = o.get("fecha_entrega_maquila") or o.get("aduana_fecha_entrega")

        # Tiempos de proceso (dias calendario)
        d_corte = dias_entre(f_corte_ini, f_corte_fin)
        d_espera_tamp = dias_entre(f_corte_fin, f_tamp)
        d_espera_sal = dias_entre(f_tamp or f_corte_fin, f_sal)
        d_maquila = dias_entre(f_sal, f_ent)
        # Lead time total: desde inicio corte (o tendido) hasta entrega maquila
        inicio_lt = f_corte_ini or f_tend_ini
        lead = dias_entre(inicio_lt, f_ent)
        # Cumplimiento
        late = None
        if f_ent and f_ent_prog:
            late = dias_entre(f_ent_prog, f_ent)  # >0 = tarde

        # Mudas: esperas positivas
        muda = 0
        for v in (d_espera_tamp, d_espera_sal):
            if v and v > 0:
                muda += v
        mudas_total += muda

        filas.append({
            "num": num, "modelo": modelo, "color": color, "maq": maq, "pzas": pzas,
            "corte": d_corte, "esp_tamp": d_espera_tamp, "esp_sal": d_espera_sal,
            "maquila": d_maquila, "lead": lead, "late": late, "muda": muda,
            "f_ini": inicio_lt, "f_ent": f_ent,
        })

        if maq and maq != "(sin asignar)":
            st = por_maq.setdefault(maq, {
                "ordenes": 0, "leads": [], "maquilas": [], "mudas": 0, "pzas": 0,
                "ontime": 0, "late": 0, "entregas": [], "semanas": set(), "meses": set()
            })
            st["ordenes"] += 1
            st["pzas"] += pzas
            if lead is not None:
                st["leads"].append(lead)
            if d_maquila is not None:
                st["maquilas"].append(d_maquila)
            st["mudas"] += muda
            if late is not None:
                if late <= 0:
                    st["ontime"] += 1
                else:
                    st["late"] += 1
            # Capacidad: registrar entrega real
            f_ent_real = o.get("fecha_entrega_maquila") or o.get("aduana_fecha_entrega")
            p_ent = int(o.get("piezas_entregadas") or 0)
            if f_ent_real and p_ent > 0:
                try:
                    de = datetime.strptime(str(f_ent_real)[:10], "%Y-%m-%d").date()
                    st["entregas"].append({"fecha": de, "pzas": p_ent})
                    # semana ISO y mes
                    st["semanas"].add(de.isocalendar()[:2])  # (year, week)
                    st["meses"].add((de.year, de.month))
                except Exception:
                    pass

    # Resumen maquilero
    maq_rows = []
    for m, st in sorted(por_maq.items(), key=lambda x: -x[1]["ordenes"]):
        avg_lead = sum(st["leads"]) / len(st["leads"]) if st["leads"] else None
        avg_maq = sum(st["maquilas"]) / len(st["maquilas"]) if st["maquilas"] else None
        # Capacidad basada en entregas reales
        total_pzas_ent = sum(e["pzas"] for e in st.get("entregas") or [])
        n_sem = max(1, len(st.get("semanas") or []))
        n_mes = max(1, len(st.get("meses") or []))
        # Si hay entregas, estimar anual = promedio mensual * 12
        cap_sem = total_pzas_ent / n_sem if st.get("entregas") else 0
        cap_mes = total_pzas_ent / n_mes if st.get("entregas") else 0
        cap_anio = cap_mes * 12
        maq_rows.append({
            "maq": m, "ordenes": st["ordenes"], "pzas": st["pzas"],
            "avg_lead": avg_lead, "avg_maq": avg_maq, "muda": st["mudas"],
            "ontime": st["ontime"], "late": st["late"],
            "cap_sem": cap_sem, "cap_mes": cap_mes, "cap_anio": cap_anio,
            "pzas_ent": total_pzas_ent,
        })

    # Top mudas
    top_mudas = sorted([f for f in filas if f["muda"] > 0], key=lambda x: -x["muda"])[:15]

    def fmt(v):
        return "-" if v is None else ("%d" % v if isinstance(v, int) else "%.1f" % v)

    # HTML
    maq_html = ""
    acum_html = ""
    cap_html = ""
    for r in maq_rows:
        maq_html += "<tr><td><strong>%s</strong></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s / %s</td></tr>" % (
            r["maq"], r["ordenes"], r["pzas"], fmt(r["avg_lead"]), fmt(r["avg_maq"]), r["muda"], r["ontime"], r["late"]
        )
        entregadas = r["ontime"] + r["late"]
        pct_tarde = (r["late"] / entregadas * 100) if entregadas else 0
        pendientes = r["ordenes"] - entregadas
        acum_html += "<tr><td><strong>%s</strong></td><td>%s</td><td>%s</td><td>%s</td><td style='color:#991b1b;font-weight:600'>%s</td><td>%.0f%%</td><td>%s</td></tr>" % (
            r["maq"], r["ordenes"], entregadas, r["ontime"], r["late"], pct_tarde, pendientes
        )
        cap_html += "<tr><td><strong>%s</strong></td><td>%s</td><td>%.0f</td><td>%.0f</td><td style='font-weight:600'>%.0f</td></tr>" % (
            r["maq"], r.get("pzas_ent") or 0, r.get("cap_sem") or 0, r.get("cap_mes") or 0, r.get("cap_anio") or 0
        )

    orden_html = ""
    for f in filas[:80]:
        late_cls = ""
        if f["late"] is not None:
            late_cls = " style='color:#991b1b;font-weight:600'" if f["late"] > 0 else " style='color:#065f46'"
        orden_html += "<tr><td>%s</td><td>%s %s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td%s>%s</td><td>%s</td></tr>" % (
            f["num"], f["modelo"], f["color"], f["maq"],
            fmt(f["corte"]), fmt(f["esp_tamp"]), fmt(f["esp_sal"]), fmt(f["maquila"]),
            late_cls, fmt(f["late"]), fmt(f["lead"]),
        )

    muda_html = ""
    for f in top_mudas:
        muda_html += "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            f["num"], f["modelo"], f["maq"], f["muda"]
        )

    # Chart data: avg lead by maquilero
    chart_labels = [r["maq"][:20] for r in maq_rows[:10]]
    chart_data = [round(r["avg_lead"] or 0, 1) for r in maq_rows[:10]]

    body = (
        '<div class="card"><h1>Analisis de tiempos (Lean)</h1>'
        '<p style="color:#64748b;font-size:.9rem">Lead time, mudas y capacidad. Horario CDMX.</p>'
        '<div class="grid3">'
        '<div class="stat"><div class="n">' + str(len(filas)) + '</div><div class="l">Ordenes</div></div>'
        '<div class="stat"><div class="n">' + str(mudas_total) + '</div><div class="l">Mudas (dias)</div></div>'
        '<div class="stat"><div class="n">' + str(len(maq_rows)) + '</div><div class="l">Maquileros</div></div>'
        '</div></div>'
        '<div class="card"><h2>Atrasos acumulados por maquilero</h2>'
        '<table style="font-size:.85rem"><thead><tr><th>Maquilero</th><th>Ordenes</th><th>Entregadas</th><th>A tiempo</th><th>Tarde</th><th>% Tarde</th><th>Pendientes</th></tr></thead><tbody>'
        + (acum_html or "<tr><td colspan=7>Sin datos</td></tr>") + '</tbody></table></div>'
        '<div class="card"><h2>Capacidad productiva estimada</h2>'
        '<p style="font-size:.82rem;color:#64748b">Basada en piezas entregadas. Semanal/mensual/anual.</p>'
        '<table style="font-size:.85rem"><thead><tr><th>Maquilero</th><th>Pzas entregadas</th><th>Cap. semanal</th><th>Cap. mensual</th><th>Cap. anual</th></tr></thead><tbody>'
        + (cap_html or "<tr><td colspan=5>Sin entregas</td></tr>") + '</tbody></table></div>'
        '<div class="card"><h2>Lead time promedio</h2>'
        '<canvas id="cLead" height="100"></canvas>'
        '<table style="margin-top:1rem;font-size:.85rem"><thead><tr><th>Maquilero</th><th>Ordenes</th><th>Piezas</th><th>Lead prom</th><th>En taller</th><th>Mudas</th><th>A tiempo/Tarde</th></tr></thead><tbody>'
        + (maq_html or "<tr><td colspan=7>Sin datos</td></tr>") + '</tbody></table></div>'
        '<div class="card"><h2>Top mudas</h2>'
        '<table style="font-size:.85rem"><thead><tr><th>Orden</th><th>Modelo</th><th>Maquilero</th><th>Dias</th></tr></thead><tbody>'
        + (muda_html or "<tr><td colspan=4>Sin mudas</td></tr>") + '</tbody></table></div>'
        '<div class="card"><h2>Detalle por orden</h2>'
        '<table style="font-size:.78rem"><thead><tr><th>Orden</th><th>Modelo</th><th>Maquilero</th><th>Corte</th><th>Esp.tampo</th><th>Esp.salida</th><th>Maquila</th><th>Retraso</th><th>Lead</th></tr></thead><tbody>'
        + (orden_html or "<tr><td colspan=9>Sin ordenes</td></tr>") + '</tbody></table></div>'
        '<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>'
        '<script>new Chart(document.getElementById("cLead"),{type:"bar",data:{labels:' + str(chart_labels).replace("'", '"') + ',datasets:[{label:"Lead",data:' + str(chart_data) + ',backgroundColor:"#4f46e5"}]},options:{indexAxis:"y",plugins:{legend:{display:false}}}});</script>'
    )
    return page("Analisis tiempos", body, session)


@app.route("/regreso-telas", methods=["GET", "POST"])
@login_required
def regreso_telas():
    """Aduana registra el regreso de tela de reposicion que envian los maquileros."""
    if not (is_aduana() or is_admin_or_gerente()):
        return page("Sin permiso", '<div class="alert alert-err">Solo Aduana, Gerente o Admin pueden registrar el regreso de telas.</div>', session)
    conn = get_db(); cur = dcur(conn)
    ensure_tela_reposicion_cols(cur)
    msg = ""
    if request.method == "POST":
        oid = request.form.get("orden_id")
        try:
            kg_reg = float(str(request.form.get("kg_regreso") or "0").replace(",", "."))
        except Exception:
            kg_reg = 0
        fecha_reg = (request.form.get("fecha_regreso") or today_mx()).strip()
        if oid:
            if USE_POSTGRES:
                cur.execute("""UPDATE ordenes SET tela_reposicion_kg_regreso=%s, tela_reposicion_fecha_regreso=%s
                               WHERE id=%s""", (kg_reg, fecha_reg, oid))
            else:
                cur.execute("""UPDATE ordenes SET tela_reposicion_kg_regreso=?, tela_reposicion_fecha_regreso=?
                               WHERE id=?""", (kg_reg, fecha_reg, oid))
            # Notificacion
            cur.execute("SELECT numero_orden FROM ordenes WHERE id=" + ph(), (oid,))
            row = cur.fetchone()
            num = (row.get("numero_orden") if isinstance(row, dict) else (row[0] if row else "")) or oid
            crear_notificacion(oid, num, "Aduana registro regreso de tela: %.2f kg el %s" % (kg_reg, fecha_reg))
            conn.commit()
            msg = "Regreso de tela guardado para orden %s" % num
    # Listar ordenes con tela de reposicion enviada
    if USE_POSTGRES:
        cur.execute("""SELECT id, numero_orden, modelo, color, maquilero, tipo,
                              tela_reposicion_kg_salida, tela_reposicion_kg_regreso, tela_reposicion_fecha_regreso,
                              fecha_salida_maquila, estado_actual
                       FROM ordenes
                       WHERE COALESCE(tela_reposicion_kg_salida,0) > 0
                       ORDER BY (tela_reposicion_kg_regreso IS NULL OR tela_reposicion_kg_regreso=0) DESC,
                                fecha_salida_maquila DESC NULLS LAST, id DESC LIMIT 300""")
    else:
        cur.execute("""SELECT id, numero_orden, modelo, color, maquilero, tipo,
                              tela_reposicion_kg_salida, tela_reposicion_kg_regreso, tela_reposicion_fecha_regreso,
                              fecha_salida_maquila, estado_actual
                       FROM ordenes
                       WHERE COALESCE(tela_reposicion_kg_salida,0) > 0
                       ORDER BY id DESC LIMIT 300""")
    rows = [dict(r) if not isinstance(r, dict) else r for r in cur.fetchall()]
    conn.close()

    tr = ""
    total_sal = total_reg = 0.0
    for o in rows:
        kg_s = float(o.get("tela_reposicion_kg_salida") or 0)
        kg_r = float(o.get("tela_reposicion_kg_regreso") or 0)
        total_sal += kg_s
        total_reg += kg_r
        dif = kg_s - kg_r
        dif_cls = " style='color:#991b1b;font-weight:600'" if dif > 0.1 else ""
        fecha_r = o.get("tela_reposicion_fecha_regreso") or ""
        form = (
            '<form method="POST" style="display:flex;gap:.3rem;align-items:center;flex-wrap:wrap">'
            '<input type="hidden" name="orden_id" value="%s">'
            '<input type="number" name="kg_regreso" step="0.01" min="0" value="%.2f" style="width:80px;margin:0">'
            '<input type="date" name="fecha_regreso" value="%s" style="width:130px;margin:0">'
            '<button class="btn btn-primary btn-sm">Guardar</button></form>'
        ) % (o["id"], kg_r, fecha_r or today_mx())
        tr += "<tr><td><a href='/orden/%s'><strong>%s</strong></a></td><td>%s %s</td><td>%s</td><td>%s</td><td>%.2f</td><td>%.2f</td><td%s>%.2f</td><td>%s</td><td>%s</td></tr>" % (
            o["id"], o.get("numero_orden") or o["id"],
            o.get("modelo") or "-", o.get("color") or "",
            o.get("maquilero") or "-", o.get("tipo") or "-",
            kg_s, kg_r, dif_cls, dif, fecha_r or "-", form
        )

    body = (
        '<div class="card"><h1>Regreso de telas de reposicion</h1>'
        '<p style="color:#64748b;font-size:.9rem">Aduana registra los kg de tela que regresan los maquileros. '
        'Se compara contra los kg que se les enviaron.</p>'
        + (('<div class="alert alert-ok">' + msg + '</div>') if msg else "")
        + '<div class="grid3">'
        '<div class="stat"><div class="n">%.1f</div><div class="l">Kg enviados</div></div>'
        '<div class="stat"><div class="n">%.1f</div><div class="l">Kg regresados</div></div>'
        '<div class="stat"><div class="n">%.1f</div><div class="l">Diferencia</div></div>'
        '</div></div>'
        '<div class="card"><table style="font-size:.82rem"><thead><tr>'
        '<th>Orden</th><th>Modelo</th><th>Maquilero</th><th>Tipo</th>'
        '<th>Kg enviados</th><th>Kg regresados</th><th>Dif.</th><th>Fecha regreso</th><th>Registrar</th>'
        '</tr></thead><tbody>%s</tbody></table></div>'
    ) % (total_sal, total_reg, total_sal - total_reg, tr or "<tr><td colspan=9>No hay ordenes con tela de reposicion enviada</td></tr>")
    return page("Regreso telas", body, session)



@app.route("/importar-entregas", methods=["GET", "POST"])
@login_required
def importar_entregas():
    """Carga CSV de entradas y casa con ordenes por OP = numero_orden."""
    if not is_admin_or_gerente():
        return page("Sin permiso", '<div class="alert alert-err">Solo Gerente o Admin pueden importar entregas.</div>', session)
    import csv, io
    msg = ""
    preview = []
    matched = 0
    not_found = []
    if request.method == "POST":
        f = request.files.get("archivo")
        if not f or not f.filename:
            msg = "Selecciona un archivo CSV"
        else:
            raw = f.read().decode("utf-8-sig", errors="replace")
            reader = csv.DictReader(io.StringIO(raw))
            # Agregar por OP
            by_op = {}
            for row in reader:
                op = (row.get("OP") or "").strip()
                if not op:
                    continue
                try:
                    uds = float(str(row.get("UNIDADES") or "0").replace(",", ""))
                except Exception:
                    uds = 0
                fecha = (row.get("FECHA") or "")[:10]
                maq = (row.get("MAQUILERO") or "").strip()
                if op not in by_op:
                    by_op[op] = {"uds": 0, "fecha": fecha, "maq": maq, "filas": 0}
                by_op[op]["uds"] += uds
                by_op[op]["filas"] += 1
                if fecha and (not by_op[op]["fecha"] or fecha > by_op[op]["fecha"]):
                    by_op[op]["fecha"] = fecha
                if maq and not by_op[op]["maq"]:
                    by_op[op]["maq"] = maq
            # Casar con ordenes (nunca mas que lo cortado)
            conn = get_db(); cur = dcur(conn)
            applied = 0
            alertas_exceso = []
            for op, data in by_op.items():
                cur.execute("SELECT id, numero_orden, piezas_cortadas, piezas_enviadas, piezas_entregadas FROM ordenes WHERE numero_orden=" + ph(), (op,))
                o = cur.fetchone()
                if not o:
                    not_found.append(op)
                    continue
                od = dict(o) if not isinstance(o, dict) else o
                oid = od["id"]
                prev_ent = int(od.get("piezas_entregadas") or 0)
                cortadas = int(od.get("piezas_cortadas") or 0)
                enviadas = int(od.get("piezas_enviadas") or 0)
                # Tope: no puede entregar mas de lo cortado (si no hay cortadas, usa enviadas)
                tope = cortadas if cortadas > 0 else enviadas
                csv_uds = int(data["uds"])
                fecha_ent = data["fecha"] or None
                exceso = 0
                status = "aplicado"
                if tope > 0 and csv_uds > tope:
                    exceso = csv_uds - tope
                    new_ent = tope
                    status = "exceso (capado a cortadas)"
                    alertas_exceso.append(op)
                    crear_notificacion(oid, op, "ALERTA: CSV trae %s piezas pero solo se cortaron %s. Se ingreso %s. Revisar y cuadrar para terminar la orden." % (csv_uds, tope, tope))
                else:
                    new_ent = csv_uds
                if new_ent > 0:
                    estado = "Terminado" if (tope > 0 and new_ent >= tope) else "Entregado_Parcial"
                    if USE_POSTGRES:
                        cur.execute("""UPDATE ordenes SET piezas_entregadas=%s, fecha_entrega_maquila=%s, estado_actual=%s WHERE id=%s""",
                                    (new_ent, fecha_ent, estado, oid))
                    else:
                        cur.execute("""UPDATE ordenes SET piezas_entregadas=?, fecha_entrega_maquila=?, estado_actual=? WHERE id=?""",
                                    (new_ent, fecha_ent, estado, oid))
                    applied += 1
                    preview.append({"op": op, "uds": new_ent, "csv": csv_uds, "tope": tope, "fecha": fecha_ent, "prev": prev_ent, "status": status, "exceso": exceso})
            conn.commit(); conn.close()
            matched = applied
            msg = "Importadas %s ordenes. %s con exceso (capadas a lo cortado). %s OPs no existen." % (applied, len(alertas_exceso), len(not_found))

    # Formulario
    body = (
        '<div class="card"><h1>Importar entregas desde CSV</h1>'
        '<p style="color:#64748b">Sube el archivo de entradas (OP = numero de orden). '
        'Se suman las unidades por orden y se actualiza piezas entregadas y fecha. '
        'Las que no coincidan se quedan para captura manual.</p>'
        + (('<div class="alert alert-ok">' + msg + '</div>') if msg else "")
        + '<form method="POST" enctype="multipart/form-data" style="margin-top:1rem">'
        '<input type="file" name="archivo" accept=".csv" required>'
        '<button class="btn btn-primary">Importar y casar</button></form></div>'
    )
    if preview:
        rows = ""
        for p in preview[:50]:
            cls = " style='color:#991b1b;font-weight:600'" if p.get("exceso") else ""
            rows += "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td%s>%s</td><td>%s</td></tr>" % (
                p["op"], p.get("csv", p["uds"]), p.get("tope", "-"), p["uds"], p["fecha"] or "-", cls, p.get("exceso") or 0, p["status"]
            )
        body += (
            '<div class="card"><h2>Aplicadas (primeras 50)</h2>'
            '<table style="font-size:.82rem"><thead><tr><th>Orden</th><th>CSV</th><th>Cortadas</th><th>Ingresadas</th><th>Fecha</th><th>Exceso</th><th>Status</th></tr></thead>'
            '<tbody>%s</tbody></table></div>' % rows
        )
    if not_found:
        body += (
            '<div class="card"><h2>No encontradas en el sistema (%s)</h2>'
            '<p style="font-size:.82rem;color:#64748b">Estas OPs del archivo no existen como ordenes. Capturalas manual si aplica.</p>'
            '<p style="font-size:.8rem">%s</p></div>' % (len(not_found), ", ".join(not_found[:30]) + ("..." if len(not_found)>30 else ""))
        )
    return page("Importar entregas", body, session)



@app.route("/recibidos")
@login_required
def recibidos():
    """Filtrar y analizar ordenes y productos recibidos (entregas)."""
    if not is_admin_or_gerente():
        return page("Sin permiso", '<div class="alert alert-err">Solo Gerente o Admin.</div>', session)
    # Filtros
    maq = (request.args.get("maquilero") or "").strip()
    modelo = (request.args.get("modelo") or "").strip()
    color = (request.args.get("color") or "").strip()
    desde = (request.args.get("desde") or "").strip()
    hasta = (request.args.get("hasta") or "").strip()
    tipo = (request.args.get("tipo") or "").strip()

    conn = get_db(); cur = dcur(conn)
    sql = """SELECT id, numero_orden, tipo, modelo, color, maquilero,
                    piezas_cortadas, piezas_enviadas, piezas_entregadas,
                    fecha_salida_maquila, fecha_entrega_programada, fecha_entrega_maquila,
                    estado_actual
             FROM ordenes
             WHERE COALESCE(piezas_entregadas,0) > 0"""
    params = []
    if maq:
        sql += " AND maquilero ILIKE " + ph() if USE_POSTGRES else " AND maquilero LIKE " + ph()
        params.append("%" + maq + "%")
    if modelo:
        sql += " AND modelo ILIKE " + ph() if USE_POSTGRES else " AND modelo LIKE " + ph()
        params.append("%" + modelo + "%")
    if color:
        sql += " AND color ILIKE " + ph() if USE_POSTGRES else " AND color LIKE " + ph()
        params.append("%" + color + "%")
    if tipo:
        sql += " AND tipo = " + ph()
        params.append(tipo)
    if desde:
        sql += " AND fecha_entrega_maquila >= " + ph()
        params.append(desde)
    if hasta:
        sql += " AND fecha_entrega_maquila <= " + ph()
        params.append(hasta)
    sql += " ORDER BY fecha_entrega_maquila DESC NULLS LAST, id DESC LIMIT 500"
    cur.execute(sql, params)
    rows = [dict(r) if not isinstance(r, dict) else r for r in cur.fetchall()]
    # Listas para filtros
    cur.execute("SELECT DISTINCT maquilero FROM ordenes WHERE maquilero IS NOT NULL AND maquilero != '' ORDER BY maquilero")
    maqs = [r.get("maquilero") if isinstance(r, dict) else r[0] for r in cur.fetchall()]
    cur.execute("SELECT DISTINCT modelo FROM ordenes WHERE modelo IS NOT NULL AND modelo != '' ORDER BY modelo")
    modelos = [r.get("modelo") if isinstance(r, dict) else r[0] for r in cur.fetchall()]
    conn.close()

    # Totales
    tot_ord = len(rows)
    tot_pzas = sum(int(r.get("piezas_entregadas") or 0) for r in rows)
    tot_cort = sum(int(r.get("piezas_cortadas") or 0) for r in rows)
    # Por maquilero
    por_maq = {}
    for r in rows:
        m = r.get("maquilero") or "(sin)"
        st = por_maq.setdefault(m, {"ord": 0, "pzas": 0})
        st["ord"] += 1
        st["pzas"] += int(r.get("piezas_entregadas") or 0)
    # Por modelo
    por_mod = {}
    for r in rows:
        md = (r.get("modelo") or "-") + " / " + (r.get("color") or "")
        st = por_mod.setdefault(md, {"ord": 0, "pzas": 0})
        st["ord"] += 1
        st["pzas"] += int(r.get("piezas_entregadas") or 0)

    # HTML filtros
    opts_maq = '<option value="">— Todos —</option>'
    for m in maqs:
        sel = " selected" if m == maq else ""
        opts_maq += '<option value="%s"%s>%s</option>' % (m, sel, m)
    opts_mod = '<option value="">— Todos —</option>'
    for m in modelos:
        sel = " selected" if m == modelo else ""
        opts_mod += '<option value="%s"%s>%s</option>' % (m, sel, m)

    filtros = (
        '<form method="GET" style="display:flex;flex-wrap:wrap;gap:.5rem;align-items:flex-end;margin-bottom:1rem">'
        '<div><label>Maquilero</label><select name="maquilero" style="min-width:160px">%s</select></div>'
        '<div><label>Modelo</label><select name="modelo" style="min-width:160px">%s</select></div>'
        '<div><label>Color</label><input name="color" value="%s" style="width:120px"></div>'
        '<div><label>Tipo</label><select name="tipo"><option value="">Todos</option><option value="Programa"%s>Programa</option><option value="Especial"%s>Especial</option></select></div>'
        '<div><label>Desde</label><input type="date" name="desde" value="%s"></div>'
        '<div><label>Hasta</label><input type="date" name="hasta" value="%s"></div>'
        '<button class="btn btn-primary btn-sm">Filtrar</button>'
        '<a href="/recibidos" class="btn btn-outline btn-sm">Limpiar</a>'
        '</form>'
    ) % (opts_maq, opts_mod, color, " selected" if tipo=="Programa" else "", " selected" if tipo=="Especial" else "", desde, hasta)

    # Tabla detalle
    tr = ""
    for r in rows[:200]:
        tr += "<tr><td><a href='/orden/%s'><strong>%s</strong></a></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            r["id"], r.get("numero_orden") or r["id"],
            r.get("tipo") or "-", r.get("modelo") or "-", r.get("color") or "-",
            r.get("maquilero") or "-", r.get("piezas_entregadas") or 0,
            (r.get("fecha_entrega_maquila") or "")[:10], r.get("estado_actual") or "-"
        )

    # Resumen maquilero
    maq_html = ""
    for m, st in sorted(por_maq.items(), key=lambda x: -x[1]["pzas"]):
        maq_html += "<tr><td><strong>%s</strong></td><td>%s</td><td>%s</td></tr>" % (m, st["ord"], st["pzas"])

    # Resumen modelo
    mod_html = ""
    for md, st in sorted(por_mod.items(), key=lambda x: -x[1]["pzas"])[:30]:
        mod_html += "<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (md, st["ord"], st["pzas"])

    body = (
        '<div class="card"><h1>Recibidos — Analisis de entregas</h1>'
        '<p style="color:#64748b;font-size:.9rem">Filtra ordenes y productos que ya se recibieron del maquilero.</p>'
        + filtros
        + '<div class="grid3">'
        '<div class="stat"><div class="n">%s</div><div class="l">Ordenes recibidas</div></div>'
        '<div class="stat"><div class="n">%s</div><div class="l">Piezas entregadas</div></div>'
        '<div class="stat"><div class="n">%s</div><div class="l">Piezas cortadas (en filtro)</div></div>'
        '</div></div>'
        '<div class="grid2">'
        '<div class="card"><h2>Por maquilero</h2><table style="font-size:.85rem"><thead><tr><th>Maquilero</th><th>Ordenes</th><th>Piezas</th></tr></thead><tbody>%s</tbody></table></div>'
        '<div class="card"><h2>Por modelo / color (top 30)</h2><table style="font-size:.85rem"><thead><tr><th>Modelo / Color</th><th>Ordenes</th><th>Piezas</th></tr></thead><tbody>%s</tbody></table></div>'
        '</div>'
        '<div class="card"><h2>Detalle (primeras 200)</h2>'
        '<table style="font-size:.78rem"><thead><tr><th>Orden</th><th>Tipo</th><th>Modelo</th><th>Color</th><th>Maquilero</th><th>Entregadas</th><th>Fecha</th><th>Estado</th></tr></thead>'
        '<tbody>%s</tbody></table></div>'
    ) % (tot_ord, tot_pzas, tot_cort, maq_html or "<tr><td colspan=3>Sin datos</td></tr>", mod_html or "<tr><td colspan=3>Sin datos</td></tr>", tr or "<tr><td colspan=8>Sin entregas</td></tr>")
    return page("Recibidos", body, session)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
