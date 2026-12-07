"""
Instrumentos dibujados: manifold con manómetros de baja y alta (psig, con escala de
temperatura de saturación del gas elegido) y termómetros de pinza en succión y línea de líquido.
Es lo que el alumno "conecta" al equipo para diagnosticar.
"""
import math

from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QPainter, QPen, QColor, QFont, QBrush, QPainterPath, QRadialGradient
from PySide6.QtWidgets import QWidget

from refrigerantes import info as ref_info, psat_fallback

try:
    from CoolProp.CoolProp import PropsSI
    _COOLPROP = True
except Exception:
    _COOLPROP = False

P_ATM = 1.01325
PSI = 14.504
ROJO, AZUL, AMARILLO = QColor("#e0362c"), QColor("#2190d0"), QColor("#f2c418")

# lado: (escala psig máx, paso mayor, paso menor, temperaturas de la escala interior, color)
ESCALAS = {
    "baja": (400, 50, 10, range(-10, 41, 10), AZUL),
    "alta": (800, 100, 20, range(0, 71, 10), ROJO),
}
INICIO, BARRIDO = 225.0, 270.0      # grados: la escala va de abajo-izquierda a abajo-derecha


def psig_sat(t_c, ref, lado):
    """Presión de saturación en psig (rocío para baja, burbuja para alta)."""
    try:
        if _COOLPROP:
            q = 1 if lado == "baja" else 0
            bar = PropsSI("P", "T", t_c + 273.15, "Q", q, ref_info(ref)["coolprop"]) / 1e5
        else:
            bar = psat_fallback(t_c, ref)
    except Exception:
        bar = psat_fallback(t_c, ref)
    return (bar - P_ATM) * PSI


class Manifold(QWidget):
    """Manifold de servicio dibujado con QPainter (se superpone a la vista 3D).
    Plegable: clic en la barra de título lo abre o lo cierra. Cerrado queda solo la barra
    con las dos presiones, para no tapar la vista 3D."""
    ANCHO, ALTO = 500, 336          # tamaño de diseño; se dibuja escalado con set_escala()
    ANCHO_CERRADO, BARRA = 390, 30
    cambio = Signal()               # cambió de tamaño (abrir/cerrar): la vista lo reubica

    def __init__(self, parent=None):
        super().__init__(parent)
        self.k = 1.0
        self.abierto = False
        self.ref = None
        self.data = None
        self._tsat_cache = {}
        self.setMouseTracking(True)
        self.setToolTip("Clic en la barra para abrir o cerrar el manifold")
        self._tamano()

    def _tamano(self):
        w, h = (self.ANCHO, self.ALTO) if self.abierto else (self.ANCHO_CERRADO, self.BARRA)
        self.setFixedSize(int(w*self.k), int(h*self.k))
        self.update()
        self.cambio.emit()

    def set_abierto(self, abierto):
        if abierto != self.abierto:
            self.abierto = abierto
            self._tamano()

    def set_escala(self, k):
        """Achica el instrumento en pantallas chicas (PCs de aula de 1366 × 768)."""
        k = round(max(0.85, min(1.0, k)), 2)
        if k != self.k:
            self.k = k
            self._tamano()

    # Clic en la barra = abrir/cerrar; el resto del clic pasa a la vista 3D (girar, elegir equipo).
    def _en_barra(self, ev):
        return ev.position().y() <= self.BARRA*self.k

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and self._en_barra(ev):
            self.set_abierto(not self.abierto)
            ev.accept()
        else:
            ev.ignore()

    def mouseMoveEvent(self, ev):
        self.setCursor(Qt.PointingHandCursor if self._en_barra(ev) else Qt.ArrowCursor)
        ev.ignore()

    def set_data(self, st):
        self.ref = st.get("ref")
        on = st["running"]
        self.data = dict(
            baja=(st["p_low"] - P_ATM) * PSI, alta=(st["p_high"] - P_ATM) * PSI,
            tsat_baja=st["tev"], tsat_alta=st["tcond"],
            t_suc=st["t_suction"], t_liq=st["t_liquid"], on=on)
        self.update()

    # ---- dibujo ----
    def _ticks_temp(self, lado):
        key = (self.ref, lado)
        if key not in self._tsat_cache:
            self._tsat_cache[key] = [(t, psig_sat(t, self.ref, lado)) for t in ESCALAS[lado][3]]
        return self._tsat_cache[key]

    def paintEvent(self, _):
        if not self.data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.k, self.k)
        w, h = (self.ANCHO, self.ALTO) if self.abierto else (self.ANCHO_CERRADO, self.BARRA)
        d = self.data
        # Cuerpo del manifold
        p.setPen(QPen(QColor("#3d5a6e"), 1))
        p.setBrush(QColor(10, 20, 30, 215))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 6, 6)
        # Barra de título (clic para abrir / cerrar)
        p.setPen(Qt.NoPen); p.setBrush(QColor(33, 144, 208, 70))
        p.drawRoundedRect(QRectF(1, 1, w - 2, self.BARRA - 2), 5, 5)
        p.setPen(QColor("#8fd3ff"))
        f = QFont(); f.setPixelSize(13); f.setBold(True); p.setFont(f)
        barra = QRectF(10, 0, w - 20, self.BARRA)
        p.drawText(barra, Qt.AlignLeft | Qt.AlignVCenter,
                   ("▾" if self.abierto else "▸") + "  MANIFOLD DE SERVICIO")
        if not self.abierto:
            p.setPen(QColor("#ffffff"))
            p.drawText(barra, Qt.AlignRight | Qt.AlignVCenter,
                       f"Baja {d['baja']:.0f} · Alta {d['alta']:.0f} psig")
            p.end()
            return
        p.setPen(QColor("#9fc0d3")); f.setBold(False); f.setPixelSize(12); p.setFont(f)
        p.drawText(barra, Qt.AlignRight | Qt.AlignVCenter,
                   f"escala interior: °C de saturación {ref_info(self.ref)['nombre']}   ✕")
        r = 104
        self._gauge(p, QPointF(w * 0.26, 150), r, "baja", d["baja"], d["tsat_baja"])
        self._gauge(p, QPointF(w * 0.74, 150), r, "alta", d["alta"], d["tsat_alta"])
        # Termómetros de pinza
        y = 272
        sh = d["t_suc"] - d["tsat_baja"]
        sc = d["tsat_alta"] - d["t_liq"]
        self._pinza(p, QRectF(8, y, w / 2 - 12, 56), AZUL, "Pinza succión", d["t_suc"],
                    f"SH = {d['t_suc']:.1f} − {d['tsat_baja']:.1f} = {sh:.1f} K" if d["on"] else "compresor detenido")
        self._pinza(p, QRectF(w / 2 + 4, y, w / 2 - 12, 56), AMARILLO, "Pinza línea de líquido", d["t_liq"],
                    f"SC = {d['tsat_alta']:.1f} − {d['t_liq']:.1f} = {sc:.1f} K" if d["on"] else "compresor detenido")
        p.end()

    def _ang(self, valor, vmax):
        frac = max(-0.03, min(1.03, valor / vmax))
        return math.radians(INICIO - BARRIDO * frac)

    def _gauge(self, p, c, r, lado, psig, tsat):
        vmax, mayor, menor, _, color = ESCALAS[lado]
        # Bisel y esfera
        g = QRadialGradient(c, r + 8)
        g.setColorAt(0.0, QColor("#f7f9fb")); g.setColorAt(0.86, QColor("#dfe6ec"))
        g.setColorAt(0.93, color.darker(130)); g.setColorAt(1.0, color.darker(170))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(g))
        p.drawEllipse(c, r + 8, r + 8)
        p.setBrush(QColor("#f9fbfc")); p.drawEllipse(c, r, r)
        # Escala psig (exterior)
        f = QFont(); f.setPixelSize(12); f.setBold(True); p.setFont(f)
        for v in range(0, vmax + 1, menor):
            a = self._ang(v, vmax)
            largo = 12 if v % mayor == 0 else 6
            p.setPen(QPen(QColor("#1d2a35"), 2.0 if v % mayor == 0 else 1.0))
            p.drawLine(QPointF(c.x() + math.cos(a) * r * 0.97, c.y() - math.sin(a) * r * 0.97),
                       QPointF(c.x() + math.cos(a) * (r * 0.97 - largo), c.y() - math.sin(a) * (r * 0.97 - largo)))
            if v % mayor == 0:
                rt = r * 0.97 - 23
                p.drawText(QRectF(c.x() + math.cos(a) * rt - 18, c.y() - math.sin(a) * rt - 8, 36, 16),
                           Qt.AlignCenter, str(v))
        # Escala de temperatura de saturación (interior, en color)
        f.setPixelSize(11); f.setBold(True); p.setFont(f)
        for t, pv in self._ticks_temp(lado):
            if not 0 <= pv <= vmax:
                continue
            a = self._ang(pv, vmax)
            r1, r2 = r * 0.60, r * 0.68
            p.setPen(QPen(color.darker(110), 2.0))
            p.drawLine(QPointF(c.x() + math.cos(a) * r1, c.y() - math.sin(a) * r1),
                       QPointF(c.x() + math.cos(a) * r2, c.y() - math.sin(a) * r2))
            rt = r * 0.49
            p.setPen(color.darker(125))
            p.drawText(QRectF(c.x() + math.cos(a) * rt - 14, c.y() - math.sin(a) * rt - 7, 28, 14),
                       Qt.AlignCenter, f"{t}")
        # Rótulos
        f.setPixelSize(12); f.setBold(True); p.setFont(f)
        p.setPen(color.darker(115))
        p.drawText(QRectF(c.x() - 25, c.y() + 12, 50, 15), Qt.AlignCenter, "BAJA" if lado == "baja" else "ALTA")
        # Lectura digital
        f.setPixelSize(17); f.setBold(True); p.setFont(f); p.setPen(QColor("#0c1a26"))
        p.drawText(QRectF(c.x() - 55, c.y() + 29, 110, 20), Qt.AlignCenter, f"{psig:.0f} psig")
        f.setPixelSize(13); f.setBold(True); p.setFont(f); p.setPen(color.darker(125))
        p.drawText(QRectF(c.x() - 60, c.y() + 50, 120, 17), Qt.AlignCenter, f"sat. {tsat:.1f} °C")
        # Aguja
        a = self._ang(psig, vmax)
        tip = QPointF(c.x() + math.cos(a) * r * 0.90, c.y() - math.sin(a) * r * 0.90)
        back = QPointF(c.x() - math.cos(a) * 14, c.y() + math.sin(a) * 14)
        n = QPointF(-math.sin(a) * 3.0, -math.cos(a) * 3.0)
        path = QPainterPath(tip); path.lineTo(back + n); path.lineTo(back - n); path.closeSubpath()
        p.setPen(Qt.NoPen); p.setBrush(QColor("#11161b")); p.drawPath(path)
        p.setBrush(color.darker(110)); p.drawEllipse(c, 6.5, 6.5)

    def _pinza(self, p, rect, color, titulo, temp, formula):
        p.setPen(QPen(QColor("#3d5a6e"), 1)); p.setBrush(QColor(20, 38, 54, 230))
        p.drawRoundedRect(rect, 5, 5)
        # Pinza dibujada (mordaza en C)
        cx, cy = rect.x() + 20, rect.center().y()
        p.setPen(QPen(color, 3.2, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(cx - 11, cy - 11, 22, 22), 40 * 16, 280 * 16)
        p.setPen(QPen(QColor("#c7d3dc"), 1.4)); p.drawLine(QPointF(cx - 3, cy), QPointF(cx + 12, cy))
        f = QFont(); f.setPixelSize(12); p.setFont(f); p.setPen(QColor("#c4d6e2"))
        p.drawText(QRectF(rect.x() + 40, rect.y() + 5, rect.width() - 44, 18), Qt.AlignLeft | Qt.AlignVCenter, titulo)
        f.setBold(True); f.setPixelSize(16); p.setFont(f); p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(rect.x() + 40, rect.y() + 4, rect.width() - 48, 20), Qt.AlignRight | Qt.AlignVCenter, f"{temp:.1f} °C")
        f.setPixelSize(13); p.setFont(f); p.setPen(color.lighter(130))
        p.drawText(QRectF(rect.x() + 40, rect.y() + 29, rect.width() - 44, 20), Qt.AlignLeft | Qt.AlignVCenter, formula)
