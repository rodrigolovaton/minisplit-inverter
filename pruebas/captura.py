"""
Abre el simulador, espera unos segundos y guarda una captura de la ventana (prueba del render 3D).
Uso:  .venv\\Scripts\\python.exe pruebas\\captura.py [R410A|R32] [ficha|-] [segundos] [falla] [oculta]
Ej.:  .venv\\Scripts\\python.exe pruebas\\captura.py R32 refrigerante 8
      .venv\\Scripts\\python.exe pruebas\\captura.py R410A condensador 8 condensador_sucio

La imagen queda en pruebas/capturas/captura_<ref>.png (carpeta ignorada por git).
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import main as m                                  # noqa: E402
from PySide6.QtWidgets import QApplication        # noqa: E402
from PySide6.QtCore import QTimer                 # noqa: E402

ref = sys.argv[1] if len(sys.argv) > 1 else "R410A"
ficha = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != "-" else None
segundos = float(sys.argv[3]) if len(sys.argv) > 3 else 6
falla = sys.argv[4] if len(sys.argv) > 4 else None
oculta = len(sys.argv) > 5 and sys.argv[5] == "oculta"

salida = os.path.join(RAIZ, "pruebas", "capturas")
os.makedirs(salida, exist_ok=True)
archivo = os.path.join(salida, f"captura_{ref}" + (f"_{falla}" if falla else "") + ".png")

app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setStyleSheet(m.STYLE)
w = m.MainWindow()
# Que la ventana quepa en la pantalla (con escala 125 % una ventana más alta deja una franja vacía)
area = app.primaryScreen().availableGeometry()
w.resize(min(1600, area.width() - 20), min(950, area.height() - 40))
w.move(area.x() + 10, area.y() + 10)
w.show()

QTimer.singleShot(300, lambda: w.ref_combo.setCurrentIndex(max(0, w.ref_combo.findData(ref))))
if falla:
    QTimer.singleShot(400, lambda: (w.modos.setCurrentIndex(1),
                                    w.falla_combo.setCurrentIndex(w.falla_combo.findData(falla)),
                                    w.chk_oculta.setChecked(oculta)))
if ficha:
    QTimer.singleShot(600, lambda: w.scene.show_equipment(ficha))


def guardar():
    # grab() de la pantalla incluye el contenido OpenGL y las etiquetas 3D
    pantalla = w.screen().grabWindow(w.winId())
    (pantalla if not pantalla.isNull() else w.grab()).save(archivo)
    st = w.view.state["st"]
    print(f"Captura: {archivo}")
    print(f"{st['source']} | {st['p_low']:.2f}/{st['p_high']:.2f} bar abs | descarga {st['t_dis']:.1f} °C | "
          f"{st['capacity']:.2f} kW | COP {st['cop']:.2f}")
    app.quit()


QTimer.singleShot(int(segundos * 1000), guardar)
app.exec()
