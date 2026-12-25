# El reloj del abuelo ⌚

**Le regalamos un reloj a mi abuelo para saber cómo está. El problema: solo él podía ver los datos.**

Esto es el panel que me monté para que toda la familia lo vea desde el móvil, sin instalar nada y sin molestarle.

![El panel en el ordenador, con datos inventados](docs/escritorio.png)

<sub>Todas las capturas usan datos inventados. Los de mi abuelo son suyos.</sub>

## El problema

Le configuré un Redmi Watch 6 Lite. Mide pasos, pulso, sueño y oxígeno en sangre, y lo guarda todo en Mi Fitness, la app de Xiaomi. Y ahí se queda: en su móvil, que es justo donde no estamos los demás.

Lo que queríamos era muy simple: abrir algo por la mañana y saber si ha dormido bien, si ha salido a andar y si el reloj sigue dando señal.

## Las opciones que miramos

| Idea | Veredicto |
|---|---|
| Compartir desde Mi Fitness | Existe una función para familiares, pero en su app no aparece |
| Conectarse al reloj por Bluetooth | Habría que tener un aparato siempre cerca de él, y la conexión va cifrada |
| [Gadgetbridge](https://gadgetbridge.org) | No lista este modelo, y sustituiría a la app que él ya usa |
| Health Connect | Otra app más en su móvil, que Android puede cerrar en segundo plano |
| **Leer la nube de Xiaomi** | **Funciona.** El reloj ya sube los datos ahí: solo había que ir a buscarlos |

La pieza clave es [mifit](https://github.com/Jenwein/mifit), una librería no oficial que lee tu propia cuenta de Mi Fitness. Las cuentas europeas empezaron a funcionar en su versión 0.4.1, publicada cinco días antes de que nos hiciera falta.

## Cómo funciona

| ⌚ | 📱 | ☁️ | 🖥️ | 👨‍👩‍👧‍👦 |
|:---:|:---:|:---:|:---:|:---:|
| **Reloj** → | **Su móvil** → | **Nube de Xiaomi** → | **Este panel** → | **La familia** |
| mide todo el día | sincroniza por Bluetooth | guarda los datos | los recoge cada 15 minutos | lo ve con una contraseña |

El abuelo no tiene que hacer nada: lleva el reloj puesto y ya está.

## Qué se ve

<img src="docs/movil.png" alt="El panel en el móvil, con datos inventados" width="300" align="right">

- **Una frase que lo resume.** «Hoy ha dormido 7 h 18 min y lleva 2.140 pasos». Si solo miras una cosa, es esa.
- **Su día en el cielo.** La cabecera es el pulso de las últimas 24 horas, sobre un cielo que se hace de noche y amanece a su hora.
- **Comparado con él mismo.** Un día normal es *su* día normal, no los 10.000 pasos de nadie.
- **El sueño, con siestas.** A qué hora se acuesta, a qué hora se levanta y si ha caído una cabezada por la tarde.
- **Un botón de «Actualizar ahora».** Mira en la nube al momento, sin esperar a los 15 minutos. Antes, el reloj tiene que haber sincronizado con su móvil.
- **Avisos con sentido.** Si pasan 24 horas sin datos, o si lleva tres días andando menos de la mitad de lo habitual.

Lo que **no** hace es opinar sobre su salud. Enseña lo que mide un reloj de pulsera: no es un aparato médico ni sirve para emergencias. Ante la duda, se le llama.

<br clear="right">

## Pruébalo sin reloj

Solo necesitas Python 3. Genera un panel con tres meses de datos inventados:

```sh
python3 demo.py demo
open demo/panel.html   # en Linux, xdg-open
```

## Móntalo para tu familia

Necesitas un servidor con Docker, un dominio y un reloj que use Mi Fitness. Y lo más importante: **que la persona que lo lleva sepa qué vais a ver y le parezca bien.**

1. Clona el repo en el servidor y prepara la configuración:

   ```sh
   git clone https://github.com/niicogrc/abuelo-panel.git && cd abuelo-panel
   cp .env.example .env && chmod 600 .env
   ```

   En `.env`, pon la contraseña de la familia en `CLAVE`. Mejor larga: `openssl rand -base64 18`.

2. En tu ordenador, inicia sesión con la cuenta de Xiaomi de quien lleva el reloj:

   ```sh
   uvx mifit@0.4.1 login
   ```

3. Pasa esa sesión al servidor, cambiando `SERVIDOR` y `RUTA`. Sirve también si algún día caduca:

   ```sh
   ssh SERVIDOR 'cd RUTA/abuelo-panel && docker compose build && docker compose run --rm -T panel sh -c "umask 077; mkdir -p ~/.mifit; cat > ~/.mifit/session.json"' < ~/.mifit/session.json
   ```

4. Arranca:
   - **Si no tienes proxy:** pon tu dominio en `DOMINIO` y ejecuta `docker compose --profile https up -d`. Caddy se encarga del certificado.
   - **Si ya tienes uno:** `docker compose up -d` y apúntalo a `127.0.0.1:8080`. Tiene que ser HTTPS o la sesión no se guarda.

> [!WARNING]
> `session.json` da acceso a **toda** la cuenta de Xiaomi, no solo a los datos de salud. Trátalo como una contraseña y bórralo de tu ordenador cuando esté en el servidor.

### Avisos por Telegram

Son opcionales. Crea un bot con @BotFather, mételo en el grupo de la familia y rellena `TELEGRAM_TOKEN` y `TELEGRAM_CHAT_ID`. Cada aviso llega una sola vez, hasta que se resuelve.

### Que se actualice solo

El servidor puede mirar `main` cada minuto y desplegarse él mismo, sin guardar ninguna credencial en GitHub. Haz un fork, clónalo en el servidor y añade a `crontab -e`:

```
* * * * * $HOME/apps/abuelo-panel/desplegar.sh >> $HOME/apps/abuelo-panel/despliegue.log 2>&1
```

Los tests se ejecutan al construir la imagen. Si fallan, o si la versión nueva no arranca, sigue la anterior.

## Por dentro

Poca cosa, a propósito: Python sin framework, SQLite y una sola página HTML, sin dependencias en el navegador.

| Fichero | Qué hace |
|---|---|
| `sync.py` | Baja los datos, los guarda, decide los avisos y genera la página |
| `server.py` | Pide la contraseña, frena los intentos fallidos y sincroniza cada 15 minutos o al pulsar el botón |
| `panel.html` | El panel entero: estilos, gráficas y todo |
| `demo.py` | Se inventa un abuelo con tres meses de datos |
| `desplegar.sh` | Despliegue automático con vuelta atrás |

Tests: `python3 test_sync.py`

## Lo que conviene saber

- **No es oficial.** Ni este proyecto ni mifit tienen relación con Xiaomi. Si cambian algo, puede dejar de funcionar.
- **Depende de su móvil.** Si el reloj no sincroniza con él, aquí no llega nada.
- **Son datos de salud.** Publica el panel siempre con HTTPS y una contraseña decente.

## Gracias

A [mifit](https://github.com/Jenwein/mifit), que hace la parte difícil. La tipografía es [Bricolage Grotesque](https://github.com/ateliertriay/bricolage), con licencia SIL Open Font ([texto](bricolage-OFL.txt)).
