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
    "baja": (400, 50, 10, range(-20, 41, 10), AZUL),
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
    ANCHO, ALTO = 430, 268          # tamaño de diseño; se dibuja escalado con set_escala()
    ANCHO_CERRADO, BARRA = 360, 28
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
        k = round(max(0.8, min(1.0, k)), 2)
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
        f = QFont(); f.setPixelSize(12); f.setBold(True); p.setFont(f)
        barra = QRectF(10, 0, w - 20, self.BARRA)
        p.drawText(barra, Qt.AlignLeft | Qt.AlignVCenter,
                   ("▾" if self.abierto else "▸") + "  MANIFOLD DE SERVICIO")
        if not self.abierto:
            p.setPen(QColor("#ffffff"))
            p.drawText(barra, Qt.AlignRight | Qt.AlignVCenter,
                       f"Baja {d['baja']:.0f} · Alta {d['alta']:.0f} psig")
            p.end()
            return
        p.setPen(QColor("#9fc0d3")); f.setBold(False); f.setPixelSize(10); p.setFont(f)
        p.drawText(barra, Qt.AlignRight | Qt.AlignVCenter,
                   f"escala interior: °C de saturación {ref_info(self.ref)['nombre']}   ✕")
        r = 88
        self._gauge(p, QPointF(w * 0.26, 124), r, "baja", d["baja"], d["tsat_baja"])
        self._gauge(p, QPointF(w * 0.74, 124), r, "alta", d["alta"], d["tsat_alta"])
        # Termómetros de pinza
        y = 230
        sh = d["t_suc"] - d["tsat_baja"]
        sc = d["tsat_alta"] - d["t_liq"]
        self._pinza(p, QRectF(8, y, w / 2 - 12, 34), AZUL, "Pinza succión", d["t_suc"],
                    f"SH = {d['t_suc']:.1f} − {d['tsat_baja']:.1f} = {sh:.1f} K" if d["on"] else "compresor detenido")
        self._pinza(p, QRectF(w / 2 + 4, y, w / 2 - 12, 34), AMARILLO, "Pinza línea de líquido", d["t_liq"],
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
        f = QFont(); f.setPixelSize(9); p.setFont(f)
        for v in range(0, vmax + 1, menor):
            a = self._ang(v, vmax)
            largo = 10 if v % mayor == 0 else 5
            p.setPen(QPen(QColor("#1d2a35"), 1.6 if v % mayor == 0 else 0.8))
            p.drawLine(QPointF(c.x() + math.cos(a) * r * 0.97, c.y() - math.sin(a) * r * 0.97),
                       QPointF(c.x() + math.cos(a) * (r * 0.97 - largo), c.y() - math.sin(a) * (r * 0.97 - largo)))
            if v % mayor == 0:
                rt = r * 0.97 - 19
                p.drawText(QRectF(c.x() + math.cos(a) * rt - 14, c.y() - math.sin(a) * rt - 6, 28, 12),
                           Qt.AlignCenter, str(v))
        # Escala de temperatura de saturación (interior, en color)
        f.setPixelSize(8); f.setBold(True); p.setFont(f)
        for t, pv in self._ticks_temp(lado):
            if not 0 <= pv <= vmax:
                continue
            a = self._ang(pv, vmax)
            r1, r2 = r * 0.60, r * 0.67
            p.setPen(QPen(color, 1.4))
            p.drawLine(QPointF(c.x() + math.cos(a) * r1, c.y() - math.sin(a) * r1),
                       QPointF(c.x() + math.cos(a) * r2, c.y() - math.sin(a) * r2))
            rt = r * 0.50
            p.drawText(QRectF(c.x() + math.cos(a) * rt - 12, c.y() - math.sin(a) * rt - 6, 24, 12),
                       Qt.AlignCenter, f"{t}")
        # Rótulos
        f.setPixelSize(10); f.setBold(True); p.setFont(f)
        p.setPen(color.darker(115))
        p.drawText(QRectF(c.x() - 40, c.y() + 14, 80, 13), Qt.AlignCenter, "BAJA" if lado == "baja" else "ALTA")
        f.setPixelSize(8); f.setBold(False); p.setFont(f); p.setPen(QColor("#5b6b78"))
        p.drawText(QRectF(c.x() - 40, c.y() - 30, 80, 11), Qt.AlignCenter, "psig")
        # Lectura digital
        f.setPixelSize(13); f.setBold(True); p.setFont(f); p.setPen(QColor("#0c1a26"))
        p.drawText(QRectF(c.x() - 50, c.y() + 30, 100, 16), Qt.AlignCenter, f"{psig:.0f} psig")
        f.setPixelSize(10); f.setBold(False); p.setFont(f); p.setPen(color.darker(120))
        p.drawText(QRectF(c.x() - 55, c.y() + 46, 110, 14), Qt.AlignCenter, f"sat. {tsat:.1f} °C")
        # Aguja
        a = self._ang(psig, vmax)
        tip = QPointF(c.x() + math.cos(a) * r * 0.90, c.y() - math.sin(a) * r * 0.90)
        back = QPointF(c.x() - math.cos(a) * 12, c.y() + math.sin(a) * 12)
        n = QPointF(-math.sin(a) * 2.6, -math.cos(a) * 2.6)
        path = QPainterPath(tip); path.lineTo(back + n); path.lineTo(back - n); path.closeSubpath()
        p.setPen(Qt.NoPen); p.setBrush(QColor("#11161b")); p.drawPath(path)
        p.setBrush(color.darker(110)); p.drawEllipse(c, 5.5, 5.5)

    def _pinza(self, p, rect, color, titulo, temp, formula):
        p.setPen(QPen(QColor("#3d5a6e"), 1)); p.setBrush(QColor(20, 38, 54, 230))
        p.drawRoundedRect(rect, 5, 5)
        # Pinza dibujada (mordaza en C)
        cx, cy = rect.x() + 17, rect.center().y()
        p.setPen(QPen(color, 3.2, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(cx - 9, cy - 9, 18, 18), 40 * 16, 280 * 16)
        p.setPen(QPen(QColor("#c7d3dc"), 1.4)); p.drawLine(QPointF(cx - 3, cy), QPointF(cx + 12, cy))
        f = QFont(); f.setPixelSize(10); p.setFont(f); p.setPen(QColor("#a9c2d3"))
        p.drawText(QRectF(rect.x() + 32, rect.y() + 2, rect.width() - 36, 14), Qt.AlignLeft, titulo)
        f.setBold(True); f.setPixelSize(12); p.setFont(f); p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(rect.x() + 32, rect.y() + 2, rect.width() - 38, 14), Qt.AlignRight, f"{temp:.1f} °C")
        f.setBold(False); f.setPixelSize(10); p.setFont(f); p.setPen(color.lighter(125))
        p.drawText(QRectF(rect.x() + 32, rect.y() + 17, rect.width() - 36, 14), Qt.AlignLeft, formula)
