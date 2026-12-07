r"""
Búsqueda de actualizaciones del simulador (solo en el ejecutable instalado).

Cómo funciona:
1. Al abrir, revisa en segundo plano el archivo  version.json  de la última versión publicada en
   GitHub (Releases). No usa la API de GitHub, así un aula entera puede abrir a la vez sin límites.
2. Si hay una versión más nueva, pregunta "¿Actualizar ahora?". Si se acepta, descarga el instalador,
   lo ejecuta en modo silencioso (cierra la app, reemplaza los archivos y la vuelve a abrir).
3. Sin internet, o si algo falla, no muestra nada y la app sigue funcionando normal; el motivo queda
   en %LOCALAPPDATA%\SimuladorMiniSplitERP\actualizacion.log. El botón "Buscar actualizaciones"
   revisa a pedido y sí muestra el resultado (ya está al día / no se pudo conectar y por qué).

Certificados: el Python del ejecutable solo confía en los certificados raíz que Windows ya tiene
descargados. En PCs de aula que casi no navegan puede faltar el de GitHub (el navegador lo baja solo,
Python no) y la conexión fallaba en silencio. Por eso se agregan también los certificados de certifi.

En desarrollo (python main.py) no revisa nada, salvo con la variable de entorno ERP_ACTUALIZAR=1.
Para desactivarlo en una PC: variable de entorno ERP_ACTUALIZAR=0.
"""
import json
import os
import ssl
import time
import subprocess
import sys
import tempfile
import threading
import urllib.request

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QMessageBox, QProgressDialog

from version import ARCHIVO_INSTALADOR, ARCHIVO_VERSION, REPO, VERSION

BASE = f"https://github.com/{REPO}/releases/latest/download/"
TIEMPO_ESPERA = 15  # segundos para conectar (aulas con internet lento)
REGISTRO = os.path.join(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(),
                        "SimuladorMiniSplitERP", "actualizacion.log")


def version_tupla(texto):
    """'v1.10.2' -> (1, 10, 2). Lo que no sea número se ignora."""
    partes = []
    for p in str(texto).strip().lstrip("vV").split("."):
        num = "".join(ch for ch in p if ch.isdigit())
        partes.append(int(num) if num else 0)
    return tuple(partes + [0]*(3 - len(partes)))


def es_mas_nueva(remota, local=VERSION):
    return version_tupla(remota) > version_tupla(local)


def debe_revisar():
    forzar = os.environ.get("ERP_ACTUALIZAR")
    if forzar is not None:
        return forzar.strip() == "1"
    return getattr(sys, "frozen", False)    # solo en el .exe de PyInstaller


def _contexto_ssl():
    """Certificados de Windows (incluye los de un proxy del colegio) + los de certifi."""
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception:
        pass
    return ctx


_CTX = None


def _pedir(url, timeout=TIEMPO_ESPERA):
    global _CTX
    if _CTX is None:
        _CTX = _contexto_ssl()
    req = urllib.request.Request(url, headers={"User-Agent": "SimuladorMiniSplitERP"})
    return urllib.request.urlopen(req, timeout=timeout, context=_CTX)


def registrar(texto):
    """Deja el resultado de la última revisión (para saber por qué no apareció el aviso)."""
    try:
        os.makedirs(os.path.dirname(REGISTRO), exist_ok=True)
        with open(REGISTRO, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  local {VERSION}  {texto}\n")
        # que no crezca sin límite
        if os.path.getsize(REGISTRO) > 50_000:
            with open(REGISTRO, encoding="utf-8") as f:
                lineas = f.readlines()[-100:]
            with open(REGISTRO, "w", encoding="utf-8") as f:
                f.writelines(lineas)
    except Exception:
        pass


def explicar(error):
    """Motivo entendible para el docente."""
    texto = repr(error)
    if "CERTIFICATE_VERIFY_FAILED" in texto or isinstance(error, ssl.SSLError):
        return "la conexión segura con GitHub fue rechazada (certificado no reconocido en esta PC o filtro de la red)"
    if "timed out" in texto or isinstance(error, TimeoutError):
        return "GitHub no respondió a tiempo (internet lento o red del aula que bloquea github.com)"
    if "getaddrinfo" in texto or "11001" in texto or "11004" in texto:
        return "esta PC no encuentra github.com (sin internet o sin DNS)"
    if "403" in texto or "407" in texto:
        return "la red del aula no permite la descarga (proxy o filtro)"
    return texto[:160]


def consultar():
    """(versión publicada, None) o (None, motivo del fallo). Reintenta una vez."""
    error = None
    for intento in range(2):
        try:
            with _pedir(BASE + ARCHIVO_VERSION) as r:
                datos = json.loads(r.read().decode("utf-8"))
            v = str(datos.get("version", "")).strip()
            if v:
                registrar(f"publicada {v}")
                return v, None
            error = ValueError("version.json sin versión")
        except Exception as e:      # noqa: BLE001 - se informa el motivo
            error = e
        if intento == 0:
            time.sleep(3)
    motivo = explicar(error)
    registrar(f"ERROR {motivo} | {error!r}"[:400])
    return None, motivo


def ultima_version():
    """Devuelve la versión publicada más reciente, o None si no se pudo saber."""
    return consultar()[0]


class Actualizador(QObject):
    """Se crea en la ventana principal; avisa y actualiza sin bloquear la simulación."""
    encontrada = Signal(str)
    resultado = Signal(str, str)     # (versión publicada, motivo del fallo) de la revisión a pedido
    progreso = Signal(int)
    descargado = Signal(str)
    fallo = Signal(str)

    def __init__(self, ventana):
        super().__init__(ventana)
        self.ventana = ventana
        self.dialogo = None
        self._cancelar = False
        self.encontrada.connect(self._preguntar)
        self.progreso.connect(self._mostrar_progreso)
        self.descargado.connect(self._instalar)
        self.fallo.connect(self._mostrar_fallo)
        self.resultado.connect(self._informar)

    # ---- 1. revisar ----
    def revisar(self):
        if not debe_revisar():
            return
        threading.Thread(target=self._revisar_hilo, daemon=True).start()

    def _revisar_hilo(self):
        nueva = ultima_version()
        if nueva and es_mas_nueva(nueva):
            self.encontrada.emit(nueva)

    # ---- 1b. revisar a pedido (botón "Buscar actualizaciones"): siempre informa ----
    def revisar_ahora(self):
        threading.Thread(target=lambda: self.resultado.emit(*[x or "" for x in consultar()]),
                         daemon=True).start()

    def _informar(self, publicada, motivo):
        if motivo:
            QMessageBox.warning(self.ventana, "Buscar actualizaciones",
                                "No se pudo revisar si hay una versión nueva.\n\n"
                                f"Motivo: {motivo}.\n\n"
                                "Prueba abrir github.com en el navegador de esta PC. Si no abre, pide que "
                                "la red del aula permita github.com y release-assets.githubusercontent.com.")
        elif es_mas_nueva(publicada):
            if getattr(sys, "frozen", False):
                self._preguntar(publicada)
            else:
                QMessageBox.information(self.ventana, "Buscar actualizaciones",
                                        "Hay una nueva versión publicada. En el código fuente se "
                                        "actualiza con  git pull.")
        else:
            QMessageBox.information(self.ventana, "Buscar actualizaciones",
                                    "Ya tienes la versión más reciente del simulador.")

    # ---- 2. preguntar ----
    def _preguntar(self, _nueva):
        caja = QMessageBox(self.ventana)
        caja.setWindowTitle("Actualización disponible")
        caja.setIcon(QMessageBox.Information)
        caja.setText("Hay una nueva versión del simulador disponible.")
        caja.setInformativeText("¿Deseas actualizar ahora? La descarga e instalación toman 1 a 2 minutos "
                                "y el simulador se vuelve a abrir solo.")
        si = caja.addButton("Actualizar ahora", QMessageBox.AcceptRole)
        caja.addButton("Más tarde", QMessageBox.RejectRole)
        caja.exec()
        if caja.clickedButton() is si:
            self._descargar()

    # ---- 3. descargar ----
    def _descargar(self):
        self._cancelar = False
        self.dialogo = QProgressDialog("Descargando la actualización...", "Cancelar", 0, 100, self.ventana)
        self.dialogo.setWindowTitle("Actualizando")
        self.dialogo.setWindowModality(Qt.WindowModal)
        self.dialogo.setMinimumDuration(0); self.dialogo.setAutoClose(False); self.dialogo.setValue(0)
        self.dialogo.canceled.connect(lambda: setattr(self, "_cancelar", True))
        threading.Thread(target=self._descargar_hilo, daemon=True).start()

    def _descargar_hilo(self):
        destino = os.path.join(tempfile.gettempdir(), ARCHIVO_INSTALADOR)
        try:
            with _pedir(BASE + ARCHIVO_INSTALADOR, timeout=30) as r, open(destino, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                leido = 0
                while True:
                    if self._cancelar:
                        raise InterruptedError
                    bloque = r.read(256*1024)
                    if not bloque:
                        break
                    f.write(bloque); leido += len(bloque)
                    if total:
                        self.progreso.emit(int(leido*100/total))
            if total and leido < total:
                raise IOError("descarga incompleta")
            self.descargado.emit(destino)
        except InterruptedError:
            self.fallo.emit("")
        except Exception as e:      # noqa: BLE001
            registrar(f"ERROR descarga {explicar(e)} | {e!r}"[:400])
            self.fallo.emit("No se pudo descargar la actualización.\n\nMotivo: " + explicar(e) +
                            ".\n\nInténtalo de nuevo con «Buscar actualizaciones».")

    def _mostrar_progreso(self, pct):
        if self.dialogo:
            self.dialogo.setValue(pct)

    def _mostrar_fallo(self, texto):
        if self.dialogo:
            self.dialogo.close(); self.dialogo = None
        if texto:
            QMessageBox.warning(self.ventana, "Actualización", texto)

    # ---- 4. instalar ----
    def _instalar(self, ruta):
        if self.dialogo:
            self.dialogo.close(); self.dialogo = None
        try:
            # Inno Setup en modo silencioso: cierra el simulador, reemplaza archivos y lo vuelve a abrir.
            subprocess.Popen([ruta, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                             close_fds=True)
        except Exception:
            QMessageBox.warning(self.ventana, "Actualización",
                                "No se pudo iniciar el instalador. Ábrelo a mano desde la carpeta temporal:\n"
                                + ruta)
            return
        self.ventana.close()
