"""
Búsqueda de actualizaciones del simulador (solo en el ejecutable instalado).

Cómo funciona:
1. Al abrir, revisa en segundo plano el archivo  version.json  de la última versión publicada en
   GitHub (Releases). No usa la API de GitHub, así un aula entera puede abrir a la vez sin límites.
2. Si hay una versión más nueva, pregunta "¿Actualizar ahora?". Si se acepta, descarga el instalador,
   lo ejecuta en modo silencioso (cierra la app, reemplaza los archivos y la vuelve a abrir).
3. Sin internet, o si algo falla, no muestra nada y la app sigue funcionando normal.

En desarrollo (python main.py) no revisa nada, salvo con la variable de entorno ERP_ACTUALIZAR=1.
Para desactivarlo en una PC: variable de entorno ERP_ACTUALIZAR=0.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import urllib.request

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QMessageBox, QProgressDialog

from version import ARCHIVO_INSTALADOR, ARCHIVO_VERSION, REPO, VERSION

BASE = f"https://github.com/{REPO}/releases/latest/download/"
TIEMPO_ESPERA = 6   # segundos para conectar (aulas con internet lento)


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


def _pedir(url, timeout=TIEMPO_ESPERA):
    req = urllib.request.Request(url, headers={"User-Agent": "SimuladorMiniSplitERP"})
    return urllib.request.urlopen(req, timeout=timeout)


def ultima_version():
    """Devuelve la versión publicada más reciente, o None si no se pudo saber."""
    try:
        with _pedir(BASE + ARCHIVO_VERSION) as r:
            datos = json.loads(r.read().decode("utf-8"))
        return str(datos.get("version", "")).strip() or None
    except Exception:
        return None


class Actualizador(QObject):
    """Se crea en la ventana principal; avisa y actualiza sin bloquear la simulación."""
    encontrada = Signal(str)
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

    # ---- 1. revisar ----
    def revisar(self):
        if not debe_revisar():
            return
        threading.Thread(target=self._revisar_hilo, daemon=True).start()

    def _revisar_hilo(self):
        nueva = ultima_version()
        if nueva and es_mas_nueva(nueva):
            self.encontrada.emit(nueva)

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
        except Exception:
            self.fallo.emit("No se pudo descargar la actualización. Revisa la conexión a internet "
                            "e inténtalo al volver a abrir el simulador.")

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
