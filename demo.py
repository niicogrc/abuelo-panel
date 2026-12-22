"""Genera un panel con datos INVENTADOS para ver el diseño: python3 demo.py CARPETA"""
import json
import math
import random
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import sync

sync.CASA = Path(sys.argv[1])
sync.CASA.mkdir(parents=True, exist_ok=True)
random.seed(4)
bd = sync.abrir_bd(":memory:")
hoy, ahora = date.today(), int(time.time())


def pon(dominio, epoch, **r):
    bd.execute("INSERT OR REPLACE INTO registros VALUES (?,?,?)", (dominio, epoch, json.dumps({"epoch_s": epoch, **r})))


def sesion(ini, minutos, fases):
    t, tramos, suma = ini, [], dict(deep=0, light=0, rem=0, awake=0)
    while t < ini + minutos * 60:
        fase = random.choices(["light", "deep", "rem", "awake"], [50, 24, 20, 6])[0] if fases else "light"
        fin = min(ini + minutos * 60, t + random.randint(12, 45) * (15 if fase == "awake" else 60))
        tramos.append(dict(start_epoch_s=t, end_epoch_s=fin, stage=fase))
        suma[fase] += (fin - t) // 60
        t = fin
    return dict(start_epoch_s=ini, end_epoch_s=t, asleep_min=minutos - suma["awake"], stages=tramos if fases else [])


for n in range(90):
    d = hoy - timedelta(days=n)
    e = int(datetime(d.year, d.month, d.day).timestamp())
    pasos = 2140 if n == 0 else int(4300 + 900 * math.sin(n / 9) + random.randint(-1100, 1300))
    noche = sesion(e - random.randint(10, 75) * 60, random.randint(400, 480), True)
    sesiones = [noche] + ([sesion(e + 15 * 3600 + 1800, random.randint(25, 50), False)] if n and random.random() < 0.6 else [])
    pon("steps", e, date=str(d), steps=pasos, distance_m=int(pasos * 0.62))
    pon("heart_rate_daily", e, date=str(d), avg_bpm=random.randint(67, 73), min_bpm=random.randint(51, 57), max_bpm=random.randint(102, 126))
    pon("sleep", e, date=str(d), asleep_min=sum(s["asleep_min"] for s in sesiones), sessions=sesiones)
    pon("spo2_daily", e, date=str(d), avg_spo2_pct=random.randint(95, 97), min_spo2_pct=random.randint(91, 94), max_spo2_pct=99)
    pon("stress_daily", e, date=str(d), avg_stress_level=random.randint(24, 38))
v = 0.0
for i in range(288, 0, -1):
    t = ahora - i * 300
    h = datetime.fromtimestamp(t).hour
    v = v * 0.8 + random.gauss(0, 2.6)
    if h != 21:  # reloj cargando
        paseo = 24 * math.exp(-(((datetime.fromtimestamp(t).hour + datetime.fromtimestamp(t).minute / 60) - 11.5) ** 2) / 0.5)
        pon("heart_rate", t, bpm=round((58 if h < 7 else 72) + v + paseo))
sync.generar(bd, [], hoy, ahora, demo=True)
