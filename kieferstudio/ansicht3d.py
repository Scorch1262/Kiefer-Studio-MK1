"""3D-Ansicht (OpenGL 3.3): Schädel, Unterkiefer, Muskeln, Scans, Schiene, Kontaktfolie."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from PySide6.QtCore import QElapsedTimer, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QImage, QLinearGradient, QMatrix3x3, QMatrix4x4, QPainter, QPen,
                           QSurfaceFormat, QVector2D, QVector3D, QVector4D)
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat,
                              QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture,
                              QOpenGLVersionFunctionsFactory, QOpenGLVersionProfile, QOpenGLVertexArrayObject)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from shiboken6 import VoidPtr

from . import thema as T
from .mechanik import Lage

GL_DEPTH, GL_COLOR, GL_STENCIL = 0x100, 0x4000, 0x400
GL_TRI, GL_UINT, GL_FLOAT = 4, 0x1405, 0x1406

VERT = """#version 330 core
layout(location=0) in vec3 aPos; layout(location=1) in vec3 aNor;
layout(location=2) in vec2 aAoW; layout(location=3) in vec3 aTeil;
layout(location=4) in float aHals;          // 0 = Kopf, 1-7 = Halswirbel, 8 = steht still
uniform mat4 uVP, uM, uMand; uniform int uMuskel; uniform float uBauch0, uBauch1, uBauch2;
uniform mat4 uHals[9]; uniform int uHalsAn;
out vec3 vPos, vOrt, vNor, vTeil; out float vAo, vW;
void main(){
  vec4 p; vec3 n;
  if(uMuskel==1){
    float w=aAoW.y;
    p=mix(vec4(aPos,1), uMand*vec4(aPos,1), w);
    n=normalize(mix(aNor, mat3(uMand)*aNor, w));
    p.xyz+=n*(uBauch0*aTeil.x+uBauch1*aTeil.y+uBauch2*aTeil.z)*4.0*w*(1.0-w);
  } else { p=uM*vec4(aPos,1); n=mat3(uM)*aNor; }
  vOrt=p.xyz;                               // ohne Halsbewegung: für Kontaktfolie und Gelenke
  if(uHalsAn==1){
    float s=clamp(aHals,0.0,8.0); int i=min(int(s),7); float f=s-float(i);
    mat4 H=uHals[i]*(1.0-f)+uHals[i+1]*f; p=H*p; n=mat3(H)*n;
  }
  vPos=p.xyz; vNor=n; vTeil=aTeil; vAo=aAoW.x; vW=aAoW.y;
  gl_Position=uVP*p;
}"""

FRAG = """#version 330 core
in vec3 vPos, vOrt, vNor, vTeil; in float vAo, vW; out vec4 aus;
uniform vec3 uFarbe0, uFarbe1, uFarbe2, uAuge, uRechts, uOben; uniform float uAlpha, uGlanz, uRand;
uniform int uMuskel, uKontakt; uniform mat3 uRb; uniform mat4 uMandInv; uniform sampler2D uKarte;
uniform vec4 uKarteG;                      // x0, y0, Zelle, Schwelle
uniform vec2 uKarteN; uniform float uInnen, uSchatten, uEigen;
uniform float uGlut0, uGlut1, uGlut2, uGlutT, uGelenkS, uGelenkR; uniform vec3 uGelenkP, uGelenkF;
uniform int uNr; uniform float uSehne;
void main(){
  if(uNr>0){ aus=vec4(float(uNr%256)/255.0,float(uNr/256)/255.0,0.0,1.0); return; }     // nur Teil-Nummer
  vec3 N=normalize(vNor), V=normalize(uAuge-vPos);
  bool hinten=dot(N,V)<0.0; if(hinten) N=-N;
  vec3 c=uFarbe0*vTeil.x+uFarbe1*vTeil.y+uFarbe2*vTeil.z;
  if(uMuskel==1){
    float sehne=smoothstep(0.90,1.0,vW)+smoothstep(0.10,0.0,vW)*0.6; c=mix(c,vec3(0.80,0.74,0.68),sehne*0.35*uSehne); }
  if(hinten) c*=uInnen;
  float ao=mix(1.0,vAo,0.92*uSchatten); ao=ao*ao*(3.0-2.0*ao)*0.35+ao*0.65;
  if(uKontakt>0){
    vec3 b; float g;
    if(uKontakt==2) b=uRb*vOrt; else b=uRb*(uMandInv*vec4(vOrt,1)).xyz;
    vec2 uv=((b.xy-uKarteG.xy)/uKarteG.z+0.5)/uKarteN;
    if(uv.x>0.0&&uv.y>0.0&&uv.x<1.0&&uv.y<1.0){
      float h=texture(uKarte,uv).r;
      g=(uKontakt==2)?(h-b.z):(b.z-h);
      vec3 nb=uRb*(hinten?-N:N); float zu=(uKontakt==2)?nb.z:-nb.z;
      if(abs(h)<500.0 && zu>0.12 && g>-1.2 && g<0.55){
        vec3 k=mix(vec3(1.0,0.16,0.14),vec3(1.0,0.72,0.30),smoothstep(0.02,0.16,g));
        k=mix(k,vec3(0.21,0.82,0.73),smoothstep(0.18,0.34,g));
        float a=(1.0-smoothstep(0.30,0.55,g))*0.92; c=mix(c,k,a); ao=mix(ao,1.0,a*0.5);
      }
    }
  }
  vec3 L1=normalize(V*0.55+uOben*0.62-uRechts*0.50), L2=normalize(V*0.6+uRechts*0.8-uOben*0.05);
  float d1=max(dot(N,L1),0.0), d2=max(dot(N,L2),0.0), kopf=max(dot(N,V),0.0);
  vec3 licht=vec3(1.0,0.965,0.91)*d1*0.64+vec3(0.72,0.84,0.95)*d2*0.20+vec3(0.98)*kopf*0.13;
  vec3 umg=mix(vec3(0.13,0.125,0.13),vec3(0.27,0.28,0.30),0.5+0.5*dot(N,uOben));
  float sp=pow(max(dot(N,normalize(L1+V)),0.0),42.0)*uGlanz;
  float fr=pow(1.0-kopf,3.0);
  float glut=uGlutT;
  if(uMuskel==1) glut=max(glut,uGlut0*vTeil.x+uGlut1*vTeil.y+uGlut2*vTeil.z);
  float gel=(uMuskel==0)?smoothstep(uGelenkR,uGelenkR*0.40,distance(vOrt,uGelenkP))*uGelenkS:0.0;
  c=mix(c,uGelenkF,gel*0.85); glut=max(glut,gel);
  vec3 f=c*(licht*mix(1.0,ao,0.55)+umg*ao*1.15)+vec3(1.0,0.97,0.92)*sp*ao+vec3(0.45,0.62,0.68)*fr*uRand*ao;
  f+=c*glut*(0.30+0.55*fr);
  f=mix(f,c*(0.62+0.38*kopf),uEigen);
  float a=uAlpha; if(uAlpha<0.995) a=max(clamp(uAlpha+fr*0.45,0.0,1.0),gel*0.92);
  aus=vec4(pow(f,vec3(0.92)),a);
}"""


def oberflaechenformat():
    f = QSurfaceFormat()
    f.setVersion(3, 3)
    f.setProfile(QSurfaceFormat.CoreProfile)
    f.setDepthBufferSize(24)
    f.setSwapInterval(1)
    return f


@dataclass
class Objekt:
    """Ein zeichnbares Teil. art: 'fest', 'uk', 'muskel', 'schiene'."""
    name: str
    gruppe: str
    art: str
    V: np.ndarray
    F: np.ndarray
    N: np.ndarray
    ao: np.ndarray
    w: np.ndarray = None
    p: np.ndarray = None
    farbe: tuple = (0.9, 0.86, 0.78)
    glanz: float = 0.10
    kontakt: int = 0                 # 1 = Oberkieferseite, 2 = Unterkieferseite
    muskel: tuple = None             # Indizes der (bis zu drei) Muskelanteile
    innen: float = 0.55
    farbe2: tuple = (0.78, 0.46, 0.44)      # Zahnfleischanteil (Spalte 2 von p)
    farbe3: tuple = None                    # Spalte 3 von p (sonst wie farbe)
    M: np.ndarray = None                    # eigene Lage (4x4), falls V nicht in Schädelkoordinaten liegt
    eigen: float = 0.0                      # 0..1: Farbe unabhängig vom Licht zeigen (Messfarben)
    sehne: float = 1.0                      # Muskelenden heller zeichnen (0: Sehnen stehen in p, Farbe farbe2)
    titel: str = ""                         # Name unter dem Mauszeiger
    info: str = ""
    h: np.ndarray = None                    # geht mit diesem Halswirbel mit (0 = Kopf ... 8 = steht still)
    daten: np.ndarray = None                # Kopie der Puffer-Daten für schnelle Teiländerungen
    vao: object = None
    vbo: object = None
    ebo: object = None
    zahl: int = 0


@dataclass
class Bild:
    """Was in einem Teilfenster zu sehen ist."""
    zustand: object = None
    farben: np.ndarray = None        # (n Muskeln, 3)
    bauch: np.ndarray = None         # Vorwölbung in mm
    titel: str = ""
    marken: list = field(default_factory=list)       # [(Punkt, Text, Farbe)]
    spiegeln: bool = False           # Kamera spiegelbildlich (Blick auf die andere Seite)
    sicht: dict = None               # Deckkraft je Gruppe, ersetzt die Einstellungen
    deckung: np.ndarray = None       # Deckkraft je Muskel
    glut: np.ndarray = None          # Leuchten je Muskel
    gelenk: tuple = None             # (Punkt, Farbe, Stärke, Radius) des hervorgehobenen Gelenks
    liste: list = None               # gestapelte Beschriftung [(Punkt, Text, Farbe)]
    spannung: np.ndarray = None      # Anspannung je Muskel (0..1) für die Beschriftung unter dem Mauszeiger
    wirbel: np.ndarray = None        # (9, 4, 4): Bewegung von Kopf, C1 bis C7 und dem Rest
    toene: dict = None               # {Teilename: (Farbe, Leuchten)} für einzelne Teile, z. B. Wirbel
    linien: list = None              # [(Punkte, Farbe, gestrichelt)] über dem Bild, z. B. die Lotlinie


class Kamera:
    def __init__(self):
        self.ziel = np.array([0.0, 18.0, 4.0])
        self.abstand = 610.0
        self.gier, self.nick = 52.0, 1.0         # Grad; 0 = von vorn, + = von rechts

    def gespiegelt(self):
        k = Kamera()
        k.setzen(self.vektor() * [-1, 1, 1, 1, -1, 1])
        return k

    def vektor(self):
        return np.concatenate([self.ziel, [self.abstand, self.gier, self.nick]])

    def setzen(self, v):
        self.ziel = np.array(v[:3], float)
        self.abstand, self.gier, self.nick = map(float, v[3:])

    def achsen(self):
        g, n = np.radians(self.gier), np.radians(self.nick)
        zu = np.array([np.sin(g) * np.cos(n), np.cos(g) * np.cos(n), np.sin(n)])     # Ziel -> Auge
        rechts = np.array([-np.cos(g), np.sin(g), 0.0])
        oben = np.cross(zu, rechts)
        return zu, rechts, oben

    def matrix(self, seitenverhaeltnis):
        zu, rechts, oben = self.achsen()
        auge = self.ziel + zu * self.abstand
        S = np.eye(4)
        S[0, :3], S[1, :3], S[2, :3] = rechts, oben, zu
        S[:3, 3] = -S[:3, :3] @ auge
        f = 1 / np.tan(np.radians(24.0) / 2)
        if seitenverhaeltnis < 1:
            f *= seitenverhaeltnis
        nah, fern = max(self.abstand - 260, 4.0), self.abstand + 320
        P = np.zeros((4, 4))
        P[0, 0], P[1, 1] = f / seitenverhaeltnis, f
        P[2, 2], P[2, 3] = (fern + nah) / (nah - fern), 2 * fern * nah / (nah - fern)
        P[3, 2] = -1
        return P @ S, auge


BLICKE = {
    "schraeg": ("Schräg", [0, 18, 4, 610, 52, 1]),
    "vorn": ("Vorn", [0, 30, 2, 610, 0, 0]),
    "rechts": ("Rechts", [0, 6, 6, 640, 90, 0]),
    "links": ("Links", [0, 6, 6, 640, -90, 0]),
    "zaehne": ("Zähne", [0, 62, -38, 235, 24, 1]),
    "gelenk": ("Gelenk", [40, 8, -10, 200, 78, 4]),
    "kauflaeche": ("Kaufläche", [0, 60, -46, 235, 180, 80]),
    "hinten": ("Hinten", [0, 6, 6, 640, 180, 0]),
    "unten": ("Unten", [0, 40, -30, 420, 0, -62]),
}
# Erweitertes Modell: die Übersichten zeigen Kopf bis Brustkorb, „Unten“ schaut am Brustkorb vorbei unter das Kinn
BLICKE_WEIT = {"schraeg": [0, -4, -130, 1530, 40, 3], "vorn": [0, 0, -130, 1530, 0, 0], "rechts": [0, -8, -130, 1530, 90, 0],
               "links": [0, -8, -130, 1530, -90, 0], "hinten": [0, -8, -130, 1530, 180, 0],
               "unten": [0, 46, -46, 470, 0, -27]}
BLICK_LAST = [0, 16, -8, 470, 80, 2]      # Seitenansicht für „Überlastung“ (zweites Bild gespiegelt)


class Ansicht3D(QOpenGLWidget):
    dateien = Signal(list)
    fehler = Signal(str)
    beruehrt = Signal()                       # Blick wurde von Hand geändert
    ABSTAND = 60, 1900                        # erlaubter Kameraabstand (mm)
    DURCHSICHTIG = ("rumpf", "schaedel", "mandibula", "zahnfleisch", "mundboden", "hals", "muskel", "nacken", "schiene",
                    "gegenkiefer", "original")

    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.setAccessibleName("3D-Ansicht")
        self.setAcceptDrops(True)
        self.setMinimumSize(420, 320)
        self.setFocusPolicy(Qt.StrongFocus)
        self.kam = Kamera()
        self.objekte = []
        self._neu, self._weg = [], []
        self.sicht = {"schaedel": 1.0, "mandibula": 1.0, "muskel": 1.0, "schiene": 0.72, "mundboden": 0.0,
                      "zahnfleisch": 1.0, "rumpf": 0.0, "hals": 0.0, "nacken": 0.0}
        self.weit = False                     # erweitertes Modell mit Hals und Brustkorb
        self.benennen = True                  # Name des Teils unter dem Mauszeiger zeigen
        self._name = None                     # (Objekt, Position, Bild-Nr.)
        self._fbo_nr = None
        self._name_takt = QTimer(self)
        self._name_takt.setSingleShot(True)
        self._name_takt.setInterval(90)
        self._name_takt.timeout.connect(self._name_suchen)
        self.setMouseTracking(True)
        self.kontaktfolie = True
        self.bilder = [Bild()]
        self.karten = {}                      # 'ohne'/'mit' -> (OK, UK)
        self._tex = {}
        self._tex_neu = False
        self.Rb = np.eye(3)
        self.zentrum = np.zeros(3)
        self.schiene_kiefer = "ok"
        self.legende = None                   # (Titel, [(Farbe, Text) ...]) Verlauf
        self.hinweis = ""
        self.bereit = False
        self.g = None
        self._fbo = self._fbo_tiefe = None
        self._maus = None
        self._vz = 1
        self._ziel = None
        self._uhr = QElapsedTimer()
        self._kamtimer = QTimer(self)
        self._kamtimer.setInterval(16)
        self._kamtimer.timeout.connect(self._kamera_schritt)
        self.drop_aktiv = False
        self.zeilen = 1                       # Teilfenster in so vielen Reihen
        self.nur_uk = False                   # Blick „Kaufläche“: nur der Unterkiefer
        self._masse = None                    # Größe des Einzelbilds beim Videoexport, sonst die des Fensters
        self._fbo_video = None

    # ------------------------------------------------------------------ Inhalte
    def setze_objekte(self, objekte):
        """Ersetzt alle Teile (Hochladen erfolgt beim nächsten Zeichnen)."""
        self._weg += self.objekte
        self.objekte = objekte
        self._neu = list(objekte)
        self.update()

    def ersetze(self, namen, objekte):
        bleibt = [o for o in self.objekte if o.name not in namen]
        self._weg += [o for o in self.objekte if o.name in namen]
        self.objekte = bleibt + objekte
        self._neu += objekte
        self.update()

    def setze_karten(self, karten):
        self.karten = karten or {}
        self._tex_neu = True
        self.update()

    # ------------------------------------------------------------------ GL
    def initializeGL(self):
        vp = QOpenGLVersionProfile()
        vp.setVersion(3, 3)
        vp.setProfile(QSurfaceFormat.CoreProfile)
        try:
            self.g = QOpenGLVersionFunctionsFactory.get(vp, self.context())
        except Exception:                                                # noqa: BLE001
            self.g = None
        if self.g is None or not self.g.initializeOpenGLFunctions():
            self.g = None
            self.fehler.emit("Die Grafikkarte stellt kein OpenGL 3.3 bereit. Bitte den Grafiktreiber aktualisieren.")
            return
        self.prog = QOpenGLShaderProgram()
        ok = (self.prog.addShaderFromSourceCode(QOpenGLShader.Vertex, VERT)
              and self.prog.addShaderFromSourceCode(QOpenGLShader.Fragment, FRAG) and self.prog.link())
        if not ok:
            txt = self.prog.log()
            self.g = None
            self.fehler.emit("Die 3D-Darstellung konnte nicht gestartet werden:\n" + txt)
            return
        self.u = {}
        # Nach einem Kontextwechsel (z. B. Fenster auf anderen Bildschirm) alles neu hochladen
        for o in self.objekte:
            o.vao = None
        self._neu = list(self.objekte)
        self._tex, self._tex_neu = {}, True
        self._fbo = self._fbo_tiefe = self._fbo_nr = self._fbo_video = None
        self.bereit = True

    def _hochladen(self, o):
        n = len(o.V)
        d = np.zeros((n, 12), np.float32)
        d[:, 0:3], d[:, 3:6] = o.V, o.N
        d[:, 6] = 1.0 if o.ao is None else o.ao
        if o.w is not None:
            d[:, 7] = o.w
        if o.p is not None:
            d[:, 8:11] = o.p
        else:
            d[:, 8] = 1
        if o.h is not None:
            d[:, 11] = o.h
        g = self.g
        o.vao = QOpenGLVertexArrayObject()
        o.vao.create()
        o.vao.bind()
        o.vbo = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
        o.vbo.create()
        o.vbo.bind()
        o.daten = d if o.farbe3 is not None else None
        b = d.tobytes()
        o.vbo.allocate(b, len(b))
        o.ebo = QOpenGLBuffer(QOpenGLBuffer.IndexBuffer)
        o.ebo.create()
        o.ebo.bind()
        b = np.ascontiguousarray(o.F, np.uint32).tobytes()
        o.ebo.allocate(b, len(b))
        for i, (k, ab) in enumerate(((3, 0), (3, 12), (2, 24), (3, 32), (1, 44))):
            g.glEnableVertexAttribArray(i)
            g.glVertexAttribPointer(i, k, GL_FLOAT, 0, 48, VoidPtr(ab))
        o.vao.release()
        o.vbo.release()
        o.ebo.release()
        o.zahl = o.F.size

    def auffrischen(self, o, i=None, ort=None, normale=None, farbe=None, dreiecke=None):
        """Ändert Ecken, Normalen oder Farben eines Teils ohne Neuaufbau. i: betroffene Ecken (None = alle)."""
        i = slice(None) if i is None else i
        if ort is not None:
            o.V[i] = ort
        if normale is not None:
            o.N[i] = normale
        if farbe is not None:
            o.p[i] = farbe
        if dreiecke is not None:
            o.F = dreiecke
        if o.vao is None or o.daten is None or self.g is None:
            self.update()
            return                                                       # wird beim nächsten Zeichnen komplett geladen
        self.makeCurrent()
        for spalte, x in ((slice(0, 3), ort), (slice(3, 6), normale), (slice(8, 11), farbe)):
            if x is not None:
                o.daten[i, spalte] = x
        if ort is not None or normale is not None or farbe is not None:
            b = o.daten.tobytes()
            o.vbo.bind()
            o.vbo.write(0, b, len(b))
            o.vbo.release()
        if dreiecke is not None:
            b = np.ascontiguousarray(dreiecke, np.uint32).tobytes()
            o.vao.bind()
            o.ebo.bind()
            o.ebo.allocate(b, len(b))
            o.vao.release()
            o.ebo.release()
            o.zahl = dreiecke.size
        self.doneCurrent()
        self.update()

    def _texturen(self):
        for t in self._tex.values():
            t[0].destroy()
        self._tex = {}
        for k, (ho, hu) in self.karten.items():
            for s, h in ((1, hu), (2, ho)):         # Oberkieferseite vergleicht mit UK-Karte und umgekehrt
                t = QOpenGLTexture(QOpenGLTexture.Target2D)
                t.setFormat(QOpenGLTexture.R32F)
                t.setSize(h.H.shape[1], h.H.shape[0])
                t.setMipLevels(1)
                t.allocateStorage(QOpenGLTexture.Red, QOpenGLTexture.Float32)
                t.setData(QOpenGLTexture.Red, QOpenGLTexture.Float32,
                          np.ascontiguousarray(h.H, np.float32).tobytes())
                t.setMinMagFilters(QOpenGLTexture.Linear, QOpenGLTexture.Linear)
                t.setWrapMode(QOpenGLTexture.ClampToEdge)
                self._tex[(k, s)] = (t, (h.x0, h.y0, h.zelle), (h.H.shape[1], h.H.shape[0]))
        self._tex_neu = False

    def _ort(self, name):
        if name not in self.u:
            self.u[name] = self.prog.uniformLocation(name)
        return self.u[name]

    def _f(self, n, x):
        self.prog.setUniformValue1f(self._ort(n), float(x))

    def _i(self, n, x):
        self.prog.setUniformValue1i(self._ort(n), int(x))

    def _v3(self, n, x):
        self.prog.setUniformValue(self._ort(n), QVector3D(float(x[0]), float(x[1]), float(x[2])))

    def _m4(self, n, M):
        self.prog.setUniformValue(self._ort(n), QMatrix4x4(*[float(x) for x in np.asarray(M).ravel()]))

    def paintGL(self):
        if self.g is None:
            p = QPainter(self)
            p.fillRect(self.rect(), QColor(T.FELD))
            p.end()
            return
        g = self.g
        r = self.devicePixelRatioF()
        W, H = max(int(self.width() * r), 1), max(int(self.height() * r), 1)
        self._vorbereiten()
        if self._fbo is None or self._fbo.width() != W or self._fbo.height() != H:
            self._fbo, self._fbo_tiefe = self._puffer(W, H)
        self._szene(W, H, r)
        g.glBindFramebuffer(0x8D40, self.defaultFramebufferObject())
        QOpenGLFramebufferObject.blitFramebuffer(None, QRect(0, 0, W, H), self._fbo, QRect(0, 0, W, H),
                                                 GL_COLOR, 0x2600)
        g.glBindFramebuffer(0x8D40, self.defaultFramebufferObject())
        g.glViewport(0, 0, W, H)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._ueberlagern(p)
        p.end()

    @staticmethod
    def _puffer(W, H, proben=4):
        f = QOpenGLFramebufferObjectFormat()
        f.setAttachment(QOpenGLFramebufferObject.CombinedDepthStencil)
        f.setSamples(proben)
        return QOpenGLFramebufferObject(W, H, f), QOpenGLFramebufferObject(W, H, f)

    def _vorbereiten(self):
        """Neue Teile hochladen, alte freigeben."""
        for o in self._weg:
            for t in (o.vao, o.vbo, o.ebo):
                if t is not None:
                    t.destroy()
            o.vao = None
        self._weg = []
        for o in self._neu:
            if o.vao is None:
                self._hochladen(o)
        self._neu = []
        if self._tex_neu:
            self._texturen()

    def _szene(self, W, H, r):
        """Zeichnet alle Teilfenster in self._fbo (W × H Bildpunkte, r Bildpunkte je Einheit)."""
        g = self.g
        self._fbo.bind()
        g.glViewport(0, 0, W, H)
        g.glDisable(0x0C11)
        c = QColor(T.FELD)
        g.glClearColor(c.redF(), c.greenF(), c.blueF(), 1)
        g.glDepthMask(1)
        g.glColorMask(1, 1, 1, 1)
        g.glClear(GL_DEPTH | GL_COLOR | GL_STENCIL)
        g.glEnable(0x0B71)                    # GL_DEPTH_TEST
        g.glDepthFunc(0x0203)                 # GL_LEQUAL
        g.glDisable(0x0B44)
        zeilen = max(1, min(self.zeilen, len(self.bilder)))
        n = -(-len(self.bilder) // zeilen)
        self._teile = []
        for i, bild in enumerate(self.bilder):
            sp, ze = i % n, i // n
            x0, x1 = W * sp // n, W * (sp + 1) // n
            y0, y1 = H * ze // zeilen, H * (ze + 1) // zeilen           # von oben gezählt
            g.glViewport(x0, H - y1, x1 - x0, y1 - y0)
            kam = self.kam.gespiegelt() if bild.spiegeln else self.kam
            VP, auge = kam.matrix((x1 - x0) / (y1 - y0))
            self._teile.append((x0 / r, y0 / r, (x1 - x0) / r, (y1 - y0) / r, VP))
            if self.objekte:
                self._zeichne(bild, VP, auge, QRect(x0, H - y1, x1 - x0, y1 - y0), kam)
        self.prog.release()
        g.glDisable(0x0BE2)
        g.glDisable(0x0B71)

    def standbild(self, breite, hoehe, skala, bilder, legende=None, zeilen=1, kamera=None, schrift=True):
        """Zeichnet ein Einzelbild in beliebiger Größe, unabhängig vom Fenster (QImage oder None ohne OpenGL).

        skala: Bildpunkte je Einheit – so groß erscheinen Schrift und Linien."""
        if self.g is None:
            return None
        self.makeCurrent()
        g = self.g
        self._vorbereiten()
        if self._fbo_video is None or self._fbo_video[0].width() != breite or self._fbo_video[0].height() != hoehe:
            self._fbo_video = (*self._puffer(breite, hoehe), QOpenGLFramebufferObject(breite, hoehe))
            if not all(f.isValid() for f in self._fbo_video):
                self._fbo_video = None
                self.doneCurrent()
                return None
        namen = ("_fbo", "_fbo_tiefe", "bilder", "legende", "zeilen", "_teile", "_name", "hinweis", "drop_aktiv", "_masse", "nur_uk")
        alt = {n: getattr(self, n, None) for n in namen}
        kam = self.kam.vektor()
        try:
            self._fbo, self._fbo_tiefe, fertig = self._fbo_video
            self.bilder, self.legende, self.zeilen = bilder, legende, zeilen
            self._name, self.hinweis, self.drop_aktiv = None, "", False
            self._masse = breite / skala, hoehe / skala
            if kamera is not None:
                self.kam.setzen(kamera)
                self.nur_uk = False
            self._szene(breite, hoehe, skala)
            feld = QRect(0, 0, breite, hoehe)
            QOpenGLFramebufferObject.blitFramebuffer(fertig, feld, self._fbo, feld, GL_COLOR, 0x2600)
            im = fertig.toImage().convertToFormat(QImage.Format_RGB32)
            g.glBindFramebuffer(0x8D40, self.defaultFramebufferObject())
            if schrift:
                p = QPainter(im)
                p.setRenderHint(QPainter.Antialiasing)
                p.scale(skala, skala)
                self._ueberlagern(p)
                p.end()
        finally:
            for n, x in alt.items():
                setattr(self, n, x)
            self.kam.setzen(kam)
            self.doneCurrent()
        return im

    def video_ende(self):
        """Speicher für Einzelbilder wieder freigeben."""
        if self._fbo_video is not None and self.g is not None:
            self.makeCurrent()
            self._fbo_video = None
            self.doneCurrent()

    def _zeichne(self, bild, VP, auge, feld, kam, nummern=False):
        g, z = self.g, bild.zustand
        self.prog.bind()
        _, rechts, oben = kam.achsen()
        self._m4("uVP", VP)
        self._v3("uAuge", auge)
        self._v3("uRechts", rechts)
        self._v3("uOben", oben)
        lage = Lage() if z is None else Lage.aus(z.lage)
        M = lage.matrix(self.zentrum)
        self._m4("uMand", M)
        self._m4("uMandInv", np.linalg.inv(M))
        self.prog.setUniformValue(self._ort("uRb"), QMatrix3x3([float(x) for x in self.Rb.ravel()]))
        S = np.eye(4)
        schiene_da = 0.0
        if z is not None and z.schiene > 0.01:
            schiene_da = z.schiene
            S[:3, 3] = self.Rb.T @ z.schiene_weg
            if self.schiene_kiefer == "uk":
                S = M @ S
        kontakt = z.kontakt if z is not None and self.kontaktfolie else ""
        self._i("uHalsAn", 0 if bild.wirbel is None else 1)
        if bild.wirbel is not None:
            for i, X in enumerate(bild.wirbel):
                self._m4(f"uHals[{i}]", X)

        def alpha(o):
            if self.nur_uk and (o.art in ("fest", "muskel") or (o.art == "schiene" and self.schiene_kiefer == "ok")):
                return 0.0
            a = (bild.sicht or self.sicht).get(o.gruppe, 1.0)
            if o.muskel is not None and bild.deckung is not None:
                a *= max(bild.deckung[i] for i in o.muskel if i is not None)
            return a * schiene_da if o.gruppe == "schiene" else a

        def eines(o, a, mat=None, farbe=None, ohne_kontakt=False):
            self._i("uMuskel", 1 if o.art == "muskel" else 0)
            m = mat if mat is not None else {"fest": np.eye(4), "uk": M, "schiene": S}.get(o.art, np.eye(4))
            self._m4("uM", m if o.M is None else m @ o.M)
            self._f("uAlpha", a)
            self._f("uGlanz", o.glanz)
            self._f("uRand", 0.55 if o.gruppe == "schiene" else 0.16)
            self._f("uInnen", o.innen)
            self._f("uEigen", o.eigen)
            self._f("uSehne", o.sehne)
            gs = 0.0 if bild.gelenk is None or farbe else bild.gelenk[2]
            self._f("uGelenkS", gs)
            if gs > 0:
                self._v3("uGelenkP", bild.gelenk[0])
                self._v3("uGelenkF", bild.gelenk[1])
                self._f("uGelenkR", bild.gelenk[3])
            ton = bild.toene.get(o.name) if bild.toene and not farbe else None
            self._f("uGlutT", ton[1] if ton else 0.0)
            eigen = farbe or (ton and ton[0])
            f = [eigen or o.farbe, eigen or o.farbe2, eigen or o.farbe3 or o.farbe]
            self._f("uSchatten", 0.0 if farbe else 1.0)
            if o.muskel is not None and bild.farben is not None:
                f = [bild.farben[i] if i is not None else f[j] for j, i in enumerate(o.muskel)]
            for i in range(3):
                self._v3(f"uFarbe{i}", f[i])
                b = 0.0
                if o.muskel is not None and bild.bauch is not None and o.muskel[i] is not None:
                    b = bild.bauch[o.muskel[i]]
                self._f(f"uBauch{i}", b)
                if o.art == "muskel":
                    gl = 0.0
                    if o.muskel is not None and bild.glut is not None and o.muskel[i] is not None:
                        gl = bild.glut[o.muskel[i]]
                    self._f(f"uGlut{i}", gl)
            t = self._tex.get((kontakt, o.kontakt)) if (o.kontakt and kontakt and not ohne_kontakt) else None
            self._i("uKontakt", o.kontakt if t else 0)
            if t:
                t[0].bind(0)
                self._i("uKarte", 0)
                self.prog.setUniformValue(self._ort("uKarteG"), QVector4D(*map(float, t[1]), 0.0))
                self.prog.setUniformValue(self._ort("uKarteN"), QVector2D(*map(float, t[2])))
            o.vao.bind()
            g.glDrawElements(GL_TRI, o.zahl, GL_UINT, VoidPtr(0))
            o.vao.release()

        g.glDisable(0x0BE2)
        if nummern:
            for nr, o in enumerate(self.objekte):
                if alpha(o) > 0.25 and o.vao is not None:
                    self._i("uNr", nr + 1)
                    eines(o, 1.0, ohne_kontakt=True)
            self._i("uNr", 0)
            return
        self._i("uNr", 0)
        for o in self.objekte:
            if alpha(o) >= 0.995:
                eines(o, 1.0)
        g.glEnable(0x0BE2)
        g.glBlendFuncSeparate(0x0302, 0x0303, 1, 0x0303)
        gruppen = []
        for name in self.DURCHSICHTIG:
            teil = [(o, alpha(o)) for o in self.objekte if o.gruppe == name and 0.01 < alpha(o) < 0.995]
            if teil:
                gruppen.append((teil, None, None))
        if z is not None and z.geist > 0.01 and getattr(self, "geist_lage", None) is not None:
            G = Lage.aus(self.geist_lage).matrix(self.zentrum)
            teil = [(o, 0.34 * z.geist) for o in self.objekte if o.gruppe == "mandibula" and o.art == "uk"]
            gruppen.append((teil, G, (0.25, 0.86, 0.78)))
        if gruppen:
            # Tiefe der undurchsichtigen Teile merken, damit sich durchsichtige Gruppen überlagern
            QOpenGLFramebufferObject.blitFramebuffer(self._fbo_tiefe, feld, self._fbo, feld, GL_DEPTH, 0x2600)
            self._fbo.bind()
        for j, (teil, mat, farbe) in enumerate(gruppen):
            if j:
                QOpenGLFramebufferObject.blitFramebuffer(self._fbo, feld, self._fbo_tiefe, feld, GL_DEPTH, 0x2600)
                self._fbo.bind()
            g.glColorMask(0, 0, 0, 0)
            for o, a in teil:
                eines(o, a, mat, farbe, True)
            g.glColorMask(1, 1, 1, 1)
            for o, a in teil:
                eines(o, a, mat, farbe, mat is not None)

    # ------------------------------------------------------------------ Name unter dem Mauszeiger
    def teil_bei(self, pos):
        """(Objekt, Bild-Nr.) unter dem Bildpunkt oder None. Zeichnet dazu 5 × 5 Bildpunkte mit Teil-Nummern."""
        if self.g is None or not self.objekte or self._neu:
            return None
        for nr, (x0, y0, b, h, VP) in enumerate(getattr(self, "_teile", [])):
            if x0 <= pos.x() < x0 + b and y0 <= pos.y() < y0 + h:
                break
        else:
            return None
        n = 5
        T_ = np.eye(4)
        T_[0, 0], T_[1, 1] = b / n, h / n
        T_[0, 3] = -((pos.x() - x0) / b * 2 - 1) * b / n
        T_[1, 3] = -(1 - (pos.y() - y0) / h * 2) * h / n
        bild = self.bilder[nr]
        kam = self.kam.gespiegelt() if bild.spiegeln else self.kam
        self.makeCurrent()
        g = self.g
        if self._fbo_nr is None:
            f = QOpenGLFramebufferObjectFormat()
            f.setAttachment(QOpenGLFramebufferObject.CombinedDepthStencil)
            self._fbo_nr = QOpenGLFramebufferObject(n, n, f)
        self._fbo_nr.bind()
        g.glViewport(0, 0, n, n)
        g.glDisable(0x0C11)
        g.glClearColor(0, 0, 0, 1)
        g.glDepthMask(1)
        g.glColorMask(1, 1, 1, 1)
        g.glClear(GL_DEPTH | GL_COLOR | GL_STENCIL)
        g.glEnable(0x0B71)
        g.glDepthFunc(0x0203)
        self._zeichne(bild, T_ @ VP, self.kam.ziel, None, kam, True)
        self.prog.release()
        g.glDisable(0x0B71)
        c = self._fbo_nr.toImage().pixelColor(n // 2, n // 2)
        self._fbo_nr.release()
        g.glBindFramebuffer(0x8D40, self.defaultFramebufferObject())
        self.doneCurrent()
        i = c.red() + 256 * c.green() - 1
        return (self.objekte[i], nr) if 0 <= i < len(self.objekte) else None

    def _name_suchen(self):
        pos = getattr(self, "_zeiger", None)
        t = self.teil_bei(pos) if pos is not None and self.benennen else None
        neu = (t[0], pos, t[1]) if t is not None and t[0].titel else None
        if (neu is None) != (self._name is None) or neu is not None:
            self._name = neu
            self.update()

    def _name_weg(self):
        self._name_takt.stop()
        self._zeiger = None
        if self._name is not None:
            self._name = None
            self.update()

    def _namensschild(self, p):
        o, pos, nr = self._name
        zeilen = [(o.titel, T.TEXT, True)]
        if o.info:
            zeilen.append((o.info, T.GEDAEMPFT, False))
        sp = self.bilder[nr].spannung if nr < len(self.bilder) else None
        if sp is not None and o.muskel is not None:
            i = [m for m in o.muskel if m is not None]
            if len(set(i)) == 3:
                t = " · ".join(f"{n} {sp[m] * 100:.0f} %" for n, m in zip(("vorn", "Mitte", "hinten"), i))
            else:
                t = f"{sp[i[0]] * 100:.0f} %"
            zeilen.append(("Anspannung " + t, T.AMBER, False))
        f = QFont(self.font())
        f.setPointSizeF(9)
        b = 0
        for t, _fw, fett in zeilen:
            f.setBold(fett)
            p.setFont(f)
            b = max(b, p.fontMetrics().horizontalAdvance(t))
        b, h = b + 22, 18 * len(zeilen) + 10
        x, y = pos.x() + 18, pos.y() + 18
        if x + b > self.width() - 10:
            x = max(10, pos.x() - 14 - b)
        if y + h > self.height() - 10:
            y = pos.y() - 14 - h
        p.setPen(QPen(QColor(T.LINIE2), 1))
        p.setBrush(T.farbe(T.KARTE, 238))
        p.drawRoundedRect(QRectF(x, y, b, h), 5, 5)
        for i, (t, fw, fett) in enumerate(zeilen):
            f.setBold(fett)
            p.setFont(f)
            p.setPen(QColor(fw))
            p.drawText(QRectF(x + 11, y + 5 + 18 * i, b, 18), Qt.AlignLeft | Qt.AlignVCenter, t)

    def aufraeumen(self):
        """Grafikspeicher freigeben, solange der Kontext noch lebt."""
        if self.g is None:
            return
        self.makeCurrent()
        for t in self._tex.values():
            t[0].destroy()
        for o in self.objekte + self._weg:
            for t in (o.vao, o.vbo, o.ebo):
                if t is not None:
                    t.destroy()
        self._tex, self.objekte, self._weg = {}, [], []
        self._fbo = self._fbo_tiefe = self._fbo_nr = self._fbo_video = None
        self.doneCurrent()
        self.g = None

    # ------------------------------------------------------------------ Überlagerung
    def _groesse(self):
        return self._masse or (self.width(), self.height())

    def _ueberlagern(self, p):
        W, H = self._groesse()
        for i, (x0, y0, b, h, VP) in enumerate(self._teile):
            bild = self.bilder[i]
            feld = QRectF(x0 + 8, y0 + 8, b - 16, h - 16)
            T.hud_ecken(p, feld)
            if bild.titel:
                f = QFont(self.font())
                f.setPointSizeF(8.5)
                f.setBold(True)
                f.setLetterSpacing(QFont.AbsoluteSpacing, 1.6)
                p.setFont(f)
                br = p.fontMetrics().horizontalAdvance(bild.titel) + 20
                p.setPen(Qt.NoPen)
                p.setBrush(T.farbe(T.FELD, 200))
                p.drawRoundedRect(QRectF(x0 + 16, y0 + 15, br, 24), 5, 5)
                p.setPen(QColor(T.AMBER if "MIT SCHIENE" in bild.titel else T.TEXT))
                p.drawText(QRectF(x0 + 26, y0 + 15, br, 24), Qt.AlignLeft | Qt.AlignVCenter, bild.titel)
            z = bild.zustand
            if z is not None and z.text:
                f = QFont(self.font())
                f.setPointSizeF(12 if len(self.bilder) == 1 else 10)
                f.setBold(True)
                p.setFont(f)
                breit = lambda zz: max(p.fontMetrics().horizontalAdvance(q) for q in zz) + 28     # noqa: E731
                zeilen = [z.text]
                if breit(zeilen) > b - 20 and " · " in z.text:           # schmales Teilbild: zweite Zeile
                    zeilen = z.text.split(" · ", 1)
                while breit(zeilen) > b - 20 and f.pointSizeF() > 6:
                    f.setPointSizeF(f.pointSizeF() - 0.5)
                    p.setFont(f)
                bx, hoch = breit(zeilen), 10 + 20 * len(zeilen)
                rr = QRectF(x0 + (b - bx) / 2, y0 + h - 28 - hoch, bx, hoch)
                p.setPen(QPen(QColor(T.LINIE2), 1))
                p.setBrush(T.farbe(T.KARTE, 225))
                p.drawRoundedRect(rr, 6, 6)
                p.setPen(QColor(T.TEXT))
                p.drawText(rr, Qt.AlignCenter, "\n".join(zeilen))
            for punkte, fw, strich in bild.linien or ():
                P = np.c_[np.asarray(punkte, float), np.ones(len(punkte))] @ VP.T
                if (P[:, 3] > 0).all():
                    st = QPen(QColor(fw), 1.5 if strich else 2.4, Qt.DashLine if strich else Qt.SolidLine, Qt.RoundCap)
                    p.setPen(st)
                    p.setBrush(Qt.NoBrush)
                    p.drawPolyline([QPointF(x0 + (q[0] / q[3] * .5 + .5) * b, y0 + (.5 - q[1] / q[3] * .5) * h) for q in P])
            for punkt, text, fw in bild.marken:
                self._marke(p, VP, x0, y0, b, h, punkt, text, fw)
            if bild.liste is not None:
                self._liste(p, VP, x0, y0, b, h, bild)
        if len(self.bilder) > 1:
            p.setPen(QPen(QColor(T.LINIE2), 1))
            for x0, y0, b, h, _ in self._teile:
                if x0 > 0:
                    p.drawLine(QPointF(x0, y0), QPointF(x0, y0 + h))
                if y0 > 0:
                    p.drawLine(QPointF(x0, y0), QPointF(x0 + b, y0))
        if self.legende:
            self._legende(p)
        if self._name is not None:
            self._namensschild(p)
        if self.hinweis:
            f = QFont(self.font())
            f.setPointSizeF(10)
            p.setFont(f)
            br = min(p.fontMetrics().horizontalAdvance(self.hinweis) + 26, W - 40)
            p.setPen(Qt.NoPen)
            p.setBrush(T.farbe(T.FELD, 190))
            p.drawRoundedRect(QRectF((W - br) / 2, H - 92, br, 24), 5, 5)
            p.setPen(QColor(T.GEDAEMPFT))
            p.drawText(QRectF(20, H - 92, W - 40, 24), Qt.AlignCenter, self.hinweis)
        if self.drop_aktiv:
            p.setPen(QPen(QColor(T.AMBER), 2, Qt.DashLine))
            p.setBrush(T.farbe(T.AMBER, 22))
            p.drawRoundedRect(QRectF(16, 16, W - 32, H - 32), 10, 10)

    def _marke(self, p, VP, x0, y0, b, h, punkt, text, fw):
        q = VP @ np.append(punkt, 1.0)
        if q[3] <= 0:
            return
        x, y = x0 + (q[0] / q[3] * .5 + .5) * b, y0 + (.5 - q[1] / q[3] * .5) * h
        if not (x0 < x < x0 + b and y0 < y < y0 + h):
            return
        f = QFont("Consolas")
        f.setStyleHint(QFont.Monospace)
        f.setPointSizeF(9)
        f.setBold(True)
        p.setFont(f)
        br = p.fontMetrics().horizontalAdvance(text) + 14
        s = 1 if x < x0 + b * 0.62 else -1
        ex, ey = x + s * 46, y + 34
        if s > 0:
            ex = min(ex, x0 + b - br - 12)
        p.setPen(QPen(QColor(fw), 1.3))
        p.setBrush(QColor(fw))
        p.drawEllipse(QPointF(x, y), 2.6, 2.6)
        p.drawLine(QPointF(x, y), QPointF(ex, ey))
        r = QRectF(ex if s > 0 else ex - br, ey - 10, br, 20)
        p.setBrush(T.farbe(T.KARTE, 230))
        p.drawRoundedRect(r, 4, 4)
        p.setPen(QColor(fw))
        p.drawText(r, Qt.AlignCenter, text)

    def _liste(self, p, VP, x0, y0, b, h, bild):
        """Beschriftungen untereinander am hinteren Bildrand, mit Linie zum jeweiligen Teil."""
        f = QFont(self.font())
        f.setPointSizeF(9)
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        orte = []
        for punkt, text, fw in bild.liste:
            if punkt is None:
                orte.append((1e9, None, text, fw))
                continue
            q = VP @ np.append(punkt, 1.0)
            if q[3] > 0:
                o = QPointF(x0 + (q[0] / q[3] * .5 + .5) * b, y0 + (.5 - q[1] / q[3] * .5) * h)
                orte.append((o.y(), o, text, fw))
        orte.sort(key=lambda o: o[0])
        hoehe = 25
        y = max(y0 + 0.62 * h, y0 + 50)
        y = min(y, y0 + h - 66 - hoehe * len(orte))
        for _, o, text, fw in orte:
            br = fm.horizontalAdvance(text) + 16
            r = QRectF(x0 + b - 18 - br if bild.spiegeln else x0 + 18, y, br, 21)
            if o is not None:
                p.setPen(QPen(QColor(fw), 1.2))
                p.drawLine(QPointF(r.left() if bild.spiegeln else r.right(), r.center().y()), o)
                p.setBrush(QColor(fw))
                p.drawEllipse(o, 2.6, 2.6)
            p.setPen(QPen(QColor(fw), 1.2))
            p.setBrush(T.farbe(T.KARTE, 235))
            p.drawRoundedRect(r, 4, 4)
            p.setPen(QColor(fw))
            p.drawText(r, Qt.AlignCenter, text)
            y += hoehe

    def _legende(self, p):
        titel, stufen = self.legende
        W = self._groesse()[0]
        b, x, y = 190, W - 190 - 28, 22
        if len(self._teile) > 1 and self._teile[-1][2] < 380:            # sonst verdeckt sie den Titel daneben
            y += 30
        p.setPen(Qt.NoPen)
        p.setBrush(T.farbe(T.FELD, 200))
        p.drawRoundedRect(QRectF(x - 12, y - 7, b + 24, 56), 6, 6)
        f = QFont(self.font())
        f.setPointSizeF(7.5)
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 1.0)
        p.setFont(f)
        p.setPen(QColor(T.GEDAEMPFT))
        p.drawText(QRectF(x, y, b, 14), Qt.AlignLeft, titel.upper())
        g = QLinearGradient(x, 0, x + b, 0)
        for i, (fw, _t) in enumerate(stufen):
            g.setColorAt(i / (len(stufen) - 1), QColor.fromRgbF(*[float(min(max(c, 0), 1)) for c in fw]))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(QRectF(x, y + 18, b, 7), 3, 3)
        f.setBold(False)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0)
        f.setPointSizeF(8)
        p.setFont(f)
        p.setPen(QColor(T.TEXT))
        al = (Qt.AlignLeft, Qt.AlignHCenter, Qt.AlignRight)
        txt = [t for _f, t in stufen if t is not None]
        for t, a in zip(txt, al if len(txt) == 3 else (al[0], al[2])):
            p.drawText(QRectF(x, y + 28, b, 14), a, t)

    # ------------------------------------------------------------------ Kamera/Maus
    def blick(self, schluessel, sofort=False):
        self.beruehrt.emit()
        self._name_weg()
        v = np.array(BLICK_LAST if schluessel == "last" else self.weit and BLICKE_WEIT.get(schluessel)
                     or BLICKE[schluessel][1], float)
        self.nur_uk = schluessel == "kauflaeche"
        a = self.kam.vektor()
        v[4] = a[4] + (v[4] - a[4] + 180) % 360 - 180        # kürzester Weg
        self._fahre_zu(v, sofort)

    def modell(self, weit, sofort=False):
        """Zwischen Kopf und erweitertem Modell wechseln: Blickrichtung bleibt, der Ausschnitt passt sich an."""
        self.weit = weit
        self.nur_uk = False
        a = self.kam.vektor()
        v = np.array((BLICKE_WEIT["schraeg"] if weit else BLICKE["schraeg"][1])[:4] + [a[4], np.clip(a[5], -30, 40)], float)
        self._name_weg()
        self._fahre_zu(v, sofort)

    def _fahre_zu(self, v, sofort):
        if sofort:
            self._kamtimer.stop()
            self.kam.setzen(v)
            self.update()
            return
        self._von, self._ziel = self.kam.vektor(), v
        self._uhr.start()
        self._kamtimer.start()

    def _kamera_schritt(self):
        x = min(self._uhr.elapsed() / 420.0, 1.0)
        e = x * x * (3 - 2 * x)
        self.kam.setzen(self._von * (1 - e) + self._ziel * e)
        if x >= 1:
            self._kamtimer.stop()
        self.update()

    def _spiegelbild(self, pos):
        for (x0, y0, b, h, _), bild in zip(getattr(self, "_teile", []), self.bilder):
            if x0 <= pos.x() < x0 + b and y0 <= pos.y() < y0 + h:
                return -1 if bild.spiegeln else 1
        return 1

    def mousePressEvent(self, e):
        self._name_weg()
        self._maus = e.position()
        self._vz = self._spiegelbild(e.position())
        self._kamtimer.stop()
        self.beruehrt.emit()

    def mouseMoveEvent(self, e):
        if self._maus is None or not e.buttons():
            self._zeiger = e.position()
            if self._name is not None:                                   # Schild läuft sofort mit, der Name folgt gleich
                self._name = (self._name[0], self._zeiger, self._name[2])
                self.update()
            if self.benennen and not self._name_takt.isActive():
                self._name_takt.start()
            return
        d = e.position() - self._maus
        d.setX(d.x() * self._vz)
        self._maus = e.position()
        schieben = e.buttons() & (Qt.RightButton | Qt.MiddleButton) or e.modifiers() & Qt.ShiftModifier
        if schieben:
            _, r, o = self.kam.achsen()
            k = self.kam.abstand * 2 * np.tan(np.radians(12)) / max(self.height(), 1)
            self.kam.ziel += (-r * d.x() + o * d.y()) * k
        elif e.buttons() & Qt.LeftButton:
            self.kam.gier += d.x() * 0.35             # Modell folgt der Maus: nach rechts ziehen dreht nach rechts
            self.kam.nick = float(np.clip(self.kam.nick + d.y() * 0.35, -89, 89))
        self.update()

    def mouseReleaseEvent(self, e):
        self._maus = None

    def leaveEvent(self, e):
        self._name_weg()
        super().leaveEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.blick("schraeg")

    def wheelEvent(self, e):
        self.beruehrt.emit()
        self._name_weg()
        self.kam.abstand = float(np.clip(self.kam.abstand * 0.9988 ** e.angleDelta().y(), *self.ABSTAND))
        self._kamtimer.stop()
        self.update()

    def keyPressEvent(self, e):
        s = {Qt.Key_Left: (-4, 0), Qt.Key_Right: (4, 0), Qt.Key_Up: (0, 4), Qt.Key_Down: (0, -4)}.get(e.key())
        if s:
            self.kam.gier += s[0]
            self.kam.nick = float(np.clip(self.kam.nick + s[1], -89, 89))
            self.update()
        else:
            super().keyPressEvent(e)

    # ------------------------------------------------------------------ Drag & Drop
    def _pfade(self, e):
        return [u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith(".stl")]

    def dragEnterEvent(self, e):
        if self._pfade(e):
            e.acceptProposedAction()
            self.drop_aktiv = True
            self.update()

    def dragLeaveEvent(self, e):
        self.drop_aktiv = False
        self.update()

    def dropEvent(self, e):
        self.drop_aktiv = False
        self.update()
        self.dateien.emit(self._pfade(e))


def hohlschattierung(V, F, N):
    """Dunkelt Fissuren und Zahnzwischenräume eines Scans leicht ab (statt teurer Verdeckung)."""
    n = len(V)
    i = np.concatenate([F[:, 0], F[:, 1], F[:, 2]])
    j = np.concatenate([F[:, 1], F[:, 2], F[:, 0]])
    zahl = np.maximum(np.bincount(i, minlength=n), 1)
    d = np.stack([np.bincount(i, V[j, k], minlength=n) for k in range(3)], 1) / zahl[:, None] - V
    kante = np.bincount(i, np.linalg.norm(V[j] - V[i], axis=1), minlength=n) / zahl
    h = (d * N).sum(1) / np.maximum(kante, 1e-6)
    for _ in range(4):
        h = 0.5 * h + 0.5 * np.bincount(i, h[j], minlength=n) / zahl
    return np.clip(1.0 - 2.6 * np.clip(h, -0.02, 0.35), 0.35, 1.0).astype(np.float32)
