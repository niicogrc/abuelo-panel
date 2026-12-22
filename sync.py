#!/usr/bin/env python3
"""Descarga los datos de Mi Fitness (vía mifit), los guarda en SQLite y genera el panel HTML.

Los datos y el panel viven en ABUELO_DIR (~/.abuelo por defecto), nunca en el repo.
"""
import base64
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

CASA = Path(os.environ.get("ABUELO_DIR", Path.home() / ".abuelo"))
MIFIT = os.environ.get("MIFIT_BIN", str(Path.home() / ".local/bin/mifit"))
AQUI = Path(__file__).resolve().parent
DIARIOS = ["steps", "heart_rate_daily", "sleep", "spo2_daily", "stress_daily"]
MUESTRAS = ["heart_rate", "spo2"]
PRIMERA_CARGA_DIAS = 30
SOLAPE_DIAS = 3  # el reloj puede subir tarde datos de días anteriores
HORAS_SIN_DATOS = 24
HORAS_CON_ERROR = 3  # un fallo suelto de Xiaomi no merece mensaje
NOMBRE = os.environ.get("NOMBRE", "El abuelo")


def abrir_bd(ruta):
    bd = sqlite3.connect(ruta)
    bd.executescript(
        """
        CREATE TABLE IF NOT EXISTS registros (
            dominio TEXT, epoch INTEGER, json TEXT, PRIMARY KEY (dominio, epoch));
        CREATE TABLE IF NOT EXISTS sincronizado (dominio TEXT PRIMARY KEY, dia TEXT);
        CREATE TABLE IF NOT EXISTS avisos (tipo TEXT PRIMARY KEY, desde INTEGER, enviado INTEGER);
        """
    )
    return bd


def exportar(dominio, desde, hasta):
    with tempfile.TemporaryDirectory() as tmp:
        salida = Path(tmp) / "datos.json"
        orden = [MIFIT, "export", dominio, "--from", str(desde), "--to", str(hasta), "--json", str(salida), "--long"]
        r = subprocess.run(orden, capture_output=True, text=True, timeout=900)
        if r.returncode != 0:
            lineas = (r.stderr or r.stdout).strip().splitlines()
            raise RuntimeError(lineas[-1] if lineas else f"mifit terminó con código {r.returncode}")
        return json.loads(salida.read_text())["records"]


def sincronizar(bd, hoy):
    errores = []
    for dominio in DIARIOS + MUESTRAS:
        previo = bd.execute("SELECT dia FROM sincronizado WHERE dominio=?", (dominio,)).fetchone()
        desde = (
            date.fromisoformat(previo[0]) - timedelta(days=SOLAPE_DIAS)
            if previo
            else hoy - timedelta(days=PRIMERA_CARGA_DIAS)
        )
        try:
            registros = exportar(dominio, desde, hoy)
        except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError) as e:
            errores.append(f"{dominio}: {e}")
            continue
        with bd:
            bd.executemany(
                "INSERT OR REPLACE INTO registros VALUES (?,?,?)",
                [(dominio, r["epoch_s"], json.dumps(r)) for r in registros],
            )
            bd.execute("INSERT OR REPLACE INTO sincronizado VALUES (?,?)", (dominio, str(hoy)))
        print(f"{dominio}: {len(registros)} registros")
    return errores


def leer(bd, dominio, desde_epoch=0):
    filas = bd.execute(
        "SELECT json FROM registros WHERE dominio=? AND epoch>=? ORDER BY epoch", (dominio, desde_epoch)
    )
    return [json.loads(f[0]) for f in filas]


def aviso_pasos(pasos, hoy):
    """Compara los 3 últimos días completos con los 14 anteriores."""
    por_dia = {p["date"]: p["steps"] for p in pasos}

    def valores(primero, ultimo):
        dias = [str(hoy - timedelta(days=n)) for n in range(primero, ultimo + 1)]
        return [por_dia[d] for d in dias if por_dia.get(d) is not None]

    recientes, previos = valores(1, 3), valores(4, 17)
    if len(recientes) < 3 or len(previos) < 7:
        return None
    media, habitual = sum(recientes) / 3, sum(previos) / len(previos)
    if habitual > 0 and media < habitual / 2:
        return f"Lleva 3 días andando menos de la mitad de lo habitual ({media:.0f} pasos al día frente a {habitual:.0f})."
    return None


def ultima_senal(bd):
    return bd.execute("SELECT MAX(epoch) FROM registros WHERE dominio IN ('heart_rate','spo2')").fetchone()[0]


def enviar_telegram(texto):
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    cuerpo = urllib.parse.urlencode({"chat_id": chat, "text": texto}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", cuerpo, timeout=20) as r:
            return r.status == 200
    except OSError as e:
        # Sin la URL: lleva el token dentro.
        print(f"ERROR telegram: {type(e).__name__}", file=sys.stderr)
        return False


def avisar(bd, errores, hoy, ahora, enviar=enviar_telegram):
    """Manda cada aviso una sola vez, hasta que se resuelva y vuelva a ocurrir."""
    activos = {}
    ultimo = ultima_senal(bd)
    if ultimo and ahora - ultimo > HORAS_SIN_DATOS * 3600 and not errores:
        activos["sin_datos"] = (0, f"No llegan datos del reloj desde hace más de {HORAS_SIN_DATOS} horas. Puede estar sin batería, sin poner o sin sincronizar con el móvil.")
    pasos = aviso_pasos(leer(bd, "steps"), hoy)
    if pasos:
        activos["pasos"] = (0, pasos)
    if errores:
        activos["error"] = (HORAS_CON_ERROR * 3600, "El panel no consigue leer los datos de Xiaomi. Puede que haya que volver a iniciar sesión.")
    with bd:
        for (tipo,) in bd.execute("SELECT tipo FROM avisos").fetchall():
            if tipo not in activos:
                bd.execute("DELETE FROM avisos WHERE tipo=?", (tipo,))
        for tipo, (espera, texto) in activos.items():
            bd.execute("INSERT OR IGNORE INTO avisos VALUES (?,?,0)", (tipo, ahora))
            desde, enviado = bd.execute("SELECT desde, enviado FROM avisos WHERE tipo=?", (tipo,)).fetchone()
            if not enviado and ahora - desde >= espera and enviar(f"{NOMBRE}: {texto}"):
                bd.execute("UPDATE avisos SET enviado=1 WHERE tipo=?", (tipo,))


def generar(bd, errores, hoy, ahora, demo=False):
    datos = {d: leer(bd, d) for d in DIARIOS}
    datos["heart_rate"] = leer(bd, "heart_rate", ahora - 86400)
    ultimo = ultima_senal(bd)
    ultimo_pulso = bd.execute("SELECT json FROM registros WHERE dominio='heart_rate' ORDER BY epoch DESC LIMIT 1").fetchone()
    aviso = aviso_pasos(datos["steps"], hoy)
    datos.update(
        generado=ahora,
        nombre=NOMBRE,
        demo=demo,
        ultimo=ultimo,
        ultimo_pulso=json.loads(ultimo_pulso[0]) if ultimo_pulso else None,
        horas_sin_datos=HORAS_SIN_DATOS,
        avisos=[aviso] if aviso else [],
        # El detalle técnico queda en el registro; la familia solo necesita saber que falla.
        errores=bool(errores),
    )
    carga = json.dumps(datos, ensure_ascii=False).replace("<", "\\u003c")
    fuente = base64.b64encode((AQUI / "bricolage.woff2").read_bytes()).decode()
    html = (AQUI / "panel.html").read_text().replace("/*FUENTE*/", fuente).replace("/*DATOS*/null", carga)
    tmp = CASA / "panel.html.tmp"
    tmp.write_text(html)
    tmp.replace(CASA / "panel.html")


def main():
    os.umask(0o077)
    CASA.mkdir(mode=0o700, exist_ok=True)
    hoy = date.today()
    print(datetime.now().isoformat(timespec="seconds"))
    bd = abrir_bd(CASA / "datos.sqlite")
    errores = sincronizar(bd, hoy)
    ahora = int(time.time())
    generar(bd, errores, hoy, ahora)
    avisar(bd, errores, hoy, ahora)
    bd.close()
    for e in errores:
        print("ERROR", e, file=sys.stderr)
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
