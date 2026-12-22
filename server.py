"""Sirve el panel tras una contraseña familiar y sincroniza cada 15 minutos."""
import hashlib
import hmac
import html
import os
import secrets
import sys
import threading
import time
import urllib.parse
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import sync

CLAVE = os.environ.get("CLAVE", "")
INSEGURO = os.environ.get("PERMITIR_HTTP") == "1"  # solo para probar en local
CADA = 900
DIAS_SESION = 90
VENTANA = 3600
MAX_POR_IP = 10
MAX_TOTAL = 60  # frena también los ataques repartidos entre muchas IP
CSP = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; font-src data:; img-src 'self' data:; manifest-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
ICONO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" fill="#1f4f8f"/><circle cx="360" cy="150" r="54" fill="#ffd27a"/><path d="M0 350h130l40-110 62 200 56-150 34 60h190v162H0z" fill="#fff"/></svg>"""
ENTRADA = """<!DOCTYPE html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Entrar</title>
<style>body{margin:0;min-height:100dvh;display:grid;place-items:center;background:linear-gradient(#17365f,#3f7fbd 70%,#e9a66b);font:17px system-ui,sans-serif;color:#191919}
form{background:#fff;padding:28px;border-radius:20px;width:min(340px,calc(100vw - 32px));box-sizing:border-box}h1{font-size:24px;margin:0 0 16px}label{display:block;margin-bottom:6px}
input,button{font:inherit;width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #8a8a8a;background:#fff;color:#191919}button{margin-top:12px;background:#1f4f8f;color:#fff;border:0;cursor:pointer}p{color:#b3261e;margin:12px 0 0}</style>
<form method="post" action="/entrar"><h1>NOMBRE</h1><label for="c">Contraseña de la familia</label><input id="c" name="clave" type="password" autocomplete="current-password" required autofocus><button>Entrar</button>ERROR</form></html>"""


class Freno:
    """Cuenta los fallos de contraseña de la última hora. Quien ya tiene sesión no se ve afectado."""

    def __init__(self):
        self.fallos, self.cerrojo = [], threading.Lock()

    def intentar(self, ip, correcta, ahora):
        """Devuelve True/False según la contraseña, o None si hay que esperar."""
        with self.cerrojo:
            self.fallos = [f for f in self.fallos if f[0] > ahora - VENTANA]
            if len(self.fallos) >= MAX_TOTAL or sum(f[1] == ip for f in self.fallos) >= MAX_POR_IP:
                return None
            if not correcta:
                self.fallos.append((ahora, ip))
            return correcta


def secreto():
    ruta = sync.CASA / "secreto"
    if not ruta.exists():
        ruta.write_text(secrets.token_hex(32))
    # Cambiar la contraseña cierra todas las sesiones.
    return hashlib.sha256((ruta.read_text() + CLAVE).encode()).digest()


def firmar(caduca, llave):
    return f"{caduca}.{hmac.new(llave, str(caduca).encode(), 'sha256').hexdigest()}"


def valida(valor, llave, ahora):
    caduca = valor.partition(".")[0]
    if not (caduca.isascii() and caduca.isdigit() and len(caduca) < 13):
        return False
    return hmac.compare_digest(valor.encode(), firmar(int(caduca), llave).encode()) and int(caduca) > ahora


class Panel(BaseHTTPRequestHandler):
    llave = b""
    freno = Freno()
    timeout = 20
    server_version = "panel"
    sys_version = ""

    def responder(self, codigo, cuerpo=b"", tipo="text/html; charset=utf-8", **cabeceras):
        self.send_response(codigo)
        base = {"Content-Type": tipo, "Content-Length": str(len(cuerpo)), "Cache-Control": "no-store", "Content-Security-Policy": CSP,
                "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow"}
        for k, v in {**base, **{k.replace("_", "-"): v for k, v in cabeceras.items()}}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(cuerpo)

    def entrada(self, codigo=200, error=""):
        aviso = f'<p role="alert">{error}</p>' if error else ""
        self.responder(codigo, ENTRADA.replace("NOMBRE", html.escape(sync.NOMBRE)).replace("ERROR", aviso).encode())

    def dentro(self):
        try:
            galleta = cookies.SimpleCookie(self.headers.get("Cookie", "")).get("sesion")
        except cookies.CookieError:
            return False
        return bool(galleta) and valida(galleta.value, self.llave, time.time())

    def do_GET(self):
        if self.path == "/salud":
            return self.responder(200, b"ok", "text/plain")
        if self.path == "/icono.svg":
            return self.responder(200, ICONO.encode(), "image/svg+xml")
        if self.path == "/manifest.json":
            m = sync.json.dumps({"name": sync.NOMBRE, "short_name": sync.NOMBRE, "start_url": "/", "display": "standalone", "background_color": "#17365f",
                                 "theme_color": "#17365f", "icons": [{"src": "/icono.svg", "sizes": "any", "type": "image/svg+xml"}]})
            return self.responder(200, m.encode(), "application/manifest+json")
        if self.path != "/":
            return self.responder(404, b"No existe", "text/plain")
        if not self.dentro():
            return self.entrada()
        try:
            self.responder(200, (sync.CASA / "panel.html").read_bytes())
        except FileNotFoundError:
            self.responder(503, "<meta charset=utf-8><meta http-equiv=refresh content=10>Preparando los primeros datos…".encode())

    do_HEAD = do_GET

    def do_POST(self):
        self.close_connection = True
        largo = self.headers.get("Content-Length", "")
        if self.path != "/entrar" or not largo.isdigit() or int(largo) > 2000:
            return self.responder(400, b"Petici\xc3\xb3n no v\xc3\xa1lida", "text/plain; charset=utf-8")
        campos = urllib.parse.parse_qs(self.rfile.read(int(largo)).decode("utf-8", "replace"))
        correcta = hmac.compare_digest(campos.get("clave", [""])[0].encode(), CLAVE.encode())
        # La última IP la añade el proxy; las anteriores las puede inventar el cliente.
        ip = self.headers.get("X-Forwarded-For", self.client_address[0]).rpartition(",")[2].strip()
        resultado = self.freno.intentar(ip, correcta, time.time())
        if resultado is None:
            return self.entrada(429, "Demasiados intentos. Espera una hora y vuelve a probar.")
        if not resultado:
            return self.entrada(401, "Esa contraseña no es. Prueba otra vez.")
        valor = firmar(int(time.time()) + DIAS_SESION * 86400, self.llave)
        seguro = "" if INSEGURO else "; Secure"
        self.responder(303, Location="/", Set_Cookie=f"sesion={valor}; Path=/; HttpOnly; SameSite=Lax; Max-Age={DIAS_SESION * 86400}{seguro}")

    def log_message(self, formato, *args):
        if self.path != "/salud":
            super().log_message(formato, *args)


def bucle():
    while True:
        try:
            sync.main()
        except Exception as e:  # el servidor debe seguir vivo y reintentar en la siguiente vuelta
            print(f"ERROR al sincronizar: {type(e).__name__}: {e}", file=sys.stderr)
        sys.stdout.flush()
        time.sleep(CADA)


def main():
    if len(CLAVE) < 8:
        sys.exit("CLAVE debe tener al menos 8 caracteres (fichero .env)")
    os.umask(0o077)
    sync.CASA.mkdir(mode=0o700, exist_ok=True)
    Panel.llave = secreto()
    threading.Thread(target=bucle, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8080), Panel).serve_forever()


if __name__ == "__main__":
    main()
