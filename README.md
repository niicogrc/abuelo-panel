# Panel del abuelo

Lee los datos de Mi Fitness cada hora con [mifit](https://github.com/Jenwein/mifit) (no oficial), los guarda en SQLite y sirve un panel con contraseña para la familia.

## Desplegar

1. Copia esta carpeta a la VPS y entra en ella.
2. `cp .env.example .env && chmod 600 .env` y rellena `CLAVE` (por ejemplo, con `openssl rand -base64 18`).
3. Construye la imagen: `docker compose build`
4. Inicia sesión con `mifit login` en tu ordenador y pasa la sesión, cambiando `VPS` y la ruta (sirve también si caduca):

   ```sh
   ssh VPS 'cd RUTA/abuelo-panel && docker compose run --rm -T panel sh -c "umask 077; mkdir -p ~/.mifit; cat > ~/.mifit/session.json"' < ~/.mifit/session.json
   ```
5. Arranca:
   - **Sin proxy en la VPS:** apunta el dominio a la VPS, pon `DOMINIO` en `.env` y `docker compose --profile https up -d`. Caddy saca el certificado.
   - **Con proxy ya instalado:** `docker compose up -d` y apúntalo a `127.0.0.1:8080` (el puerto se cambia con `PUERTO`). Tiene que ser HTTPS: sin él, la sesión no se guarda.
6. Comprueba: `docker compose logs panel`

`session.json` da acceso a **toda** la cuenta de Xiaomi: no lo subas a git ni lo incluyas en copias sin cifrar.

## Despliegue automático

El servidor consulta `main` cada minuto y se actualiza solo, sin guardar credenciales en GitHub. Con la carpeta clonada en él, añade a `crontab -e`:

```
* * * * * $HOME/apps/abuelo-panel/desplegar.sh >> $HOME/apps/abuelo-panel/despliegue.log 2>&1
```

Los tests se ejecutan al construir la imagen. Si fallan, o si la versión nueva no arranca, sigue la anterior y queda anotado en `despliegue.log`.

## Avisos por Telegram (opcional)

Crea un bot con @BotFather, mételo en el grupo de la familia y rellena `TELEGRAM_TOKEN` y `TELEGRAM_CHAT_ID`. Avisa si pasan 24 h sin datos, si anda menos de la mitad de lo habitual durante 3 días o si falla la lectura durante 3 h. Cada aviso llega una sola vez.

## Desarrollo

- Tests: `python3 test_sync.py`
- Panel con datos inventados: `python3 demo.py /tmp/demo`

## Licencias

La tipografía Bricolage Grotesque se distribuye con la SIL Open Font License (`bricolage-OFL.txt`).
