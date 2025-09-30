
"""
Reproductor 'Harmony' - demo en un solo archivo
Requirements:
  - Python 3.8+
  - pip install PyQt5 python-vlc yt-dlp requests

Descripción:
  - Busca en YouTube usando la sintaxis `ytsearchN:` de yt-dlp (no requiere API key).
  - Muestra resultados (título, duración, miniatura).
  - Al seleccionar una pista, extrae la URL del mejor formato de audio y la reproduce con VLC (python-vlc).
  - Controles: reproducir/pausar, stop, siguiente/anterior, volumen, barra de progreso.
  - Visual simple: miniatura + animación de barras (pseudo-visualizador).

Notas legales/uso:
  - Respeta los derechos de autor y términos de servicio de YouTube. Este script es para uso personal y educativo.

Ejecutar:
  python ReproductorHarmony_Python.py

"""

import sys
import threading
import random
import requests
from yt_dlp import YoutubeDL
import vlc
from PyQt5 import QtWidgets, QtGui, QtCore

# =======================
# Configuración de yt-dlp
# =======================
# Aquí le decimos a yt-dlp que solo queremos el mejor audio posible, sin descargar.
YTDLP_OPTS = {
    'format': 'bestaudio/best',
    'noplaylist': True,
    'quiet': True,
    'skip_download': True,
}


# ==================
# Clase Track (canción)
# ==================
# Esta clase representa una canción/resultado de búsqueda.
# Guarda información como título, duración, URL, miniatura y la URL directa de audio.
class Track:
    def __init__(self, info):
        self.title = info.get('title')
        self.duration = info.get('duration')
        self.webpage_url = info.get('webpage_url')
        self.thumbnail = info.get('thumbnail')
        self.audio_url = None

        # Buscamos entre los formatos el mejor audio disponible
        formats = info.get('formats') or []
        best = None
        for f in formats:
            if f.get('acodec') != 'none' and f.get('filesize') is not None:
                if best is None or (f.get('abr') or 0) > (best.get('abr') or 0):
                    best = f
        if best:
            self.audio_url = best.get('url')
        else:
            self.audio_url = info.get('url')

    # Convierte la duración en formato mm:ss o hh:mm:ss
    def pretty_duration(self):
        if not self.duration:
            return "-"
        m, s = divmod(int(self.duration), 60)
        h, m = divmod(m, 60)
        if h:
            return f"{h}:{m:02d}:{s:02d}"
        return f"{m}:{s:02d}"


# ==========================
# Clase principal HarmonyPlayer
# ==========================
# Es la ventana principal del reproductor. Maneja:
# - La interfaz gráfica (PyQt5)
# - La búsqueda en YouTube
# - El control de la playlist
# - El uso del motor de VLC para reproducir música
class HarmonyPlayer(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Reproductor de Musica Christian Campos')
        self.resize(900, 560)

        # Instancias de yt-dlp y VLC
        self.ydl = YoutubeDL(YTDLP_OPTS)
        self.vlc_instance = vlc.Instance()
        self.player = self.vlc_instance.media_player_new()

        # Playlist de canciones
        self.playlist = []
        self.current_index = -1

        # Construimos la interfaz y timers
        self.build_ui()
        self.setup_timers()

    # ==================
    # Interfaz gráfica
    # ==================
    def build_ui(self):
        layout = QtWidgets.QHBoxLayout(self)

        # ----------- IZQUIERDA: controles y visualizador -----------
        left = QtWidgets.QVBoxLayout()

        # Miniatura del video (imagen del track)
        self.thumbnail_label = QtWidgets.QLabel()
        self.thumbnail_label.setFixedSize(360, 360)
        self.thumbnail_label.setStyleSheet('background: #222;')
        self.thumbnail_label.setAlignment(QtCore.Qt.AlignCenter)
        left.addWidget(self.thumbnail_label, alignment=QtCore.Qt.AlignCenter)

        # Visualizador simple (barras animadas al azar)
        self.visualizer = VisualizerWidget()
        self.visualizer.setFixedHeight(120)
        left.addWidget(self.visualizer)

        # Controles de reproducción
        controls = QtWidgets.QHBoxLayout()
        self.play_btn = QtWidgets.QPushButton('▶')  # Play/Pause
        self.play_btn.clicked.connect(self.play_pause)
        controls.addWidget(self.play_btn)

        self.stop_btn = QtWidgets.QPushButton('■')  # Stop
        self.stop_btn.clicked.connect(self.stop)
        controls.addWidget(self.stop_btn)

        self.prev_btn = QtWidgets.QPushButton('⟸')  # Canción anterior
        self.prev_btn.clicked.connect(self.prev)
        controls.addWidget(self.prev_btn)

        self.next_btn = QtWidgets.QPushButton('⟹')  # Siguiente canción
        self.next_btn.clicked.connect(self.next)
        controls.addWidget(self.next_btn)

        left.addLayout(controls)

        # Barra de progreso
        self.position_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.position_slider.setRange(0, 1000)
        self.position_slider.sliderMoved.connect(self.seek)
        left.addWidget(self.position_slider)

        # Tiempo y volumen
        time_layout = QtWidgets.QHBoxLayout()
        self.time_label = QtWidgets.QLabel('00:00 / 00:00')
        time_layout.addWidget(self.time_label)
        time_layout.addStretch()

        self.volume_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(80)
        self.volume_slider.valueChanged.connect(self.set_volume)
        time_layout.addWidget(QtWidgets.QLabel('Vol'))
        time_layout.addWidget(self.volume_slider)
        left.addLayout(time_layout)

        layout.addLayout(left, stretch=1)

        # ----------- DERECHA: búsqueda y playlist -----------
        right = QtWidgets.QVBoxLayout()

        # Barra de búsqueda
        search_layout = QtWidgets.QHBoxLayout()
        self.search_input = QtWidgets.QLineEdit()
        self.search_input.setPlaceholderText('Buscar en YouTube...')
        self.search_input.returnPressed.connect(self.do_search)
        search_layout.addWidget(self.search_input)

        self.search_btn = QtWidgets.QPushButton('Buscar')
        self.search_btn.clicked.connect(self.do_search)
        search_layout.addWidget(self.search_btn)
        right.addLayout(search_layout)

        # Resultados de búsqueda
        self.results_list = QtWidgets.QListWidget()
        self.results_list.itemDoubleClicked.connect(self.add_from_result)
        right.addWidget(QtWidgets.QLabel('Resultados (doble click para añadir)'))
        right.addWidget(self.results_list, stretch=1)

        # Playlist
        right.addWidget(QtWidgets.QLabel('Playlist'))
        self.playlist_list = QtWidgets.QListWidget()
        self.playlist_list.itemDoubleClicked.connect(self.play_from_playlist)
        right.addWidget(self.playlist_list, stretch=1)

        layout.addLayout(right, stretch=1)

    # ==================
    # Timers (para refrescar la UI)
    # ==================
    def setup_timers(self):
        # Refresca cada 0.5s el tiempo/posición de la canción
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.poll)
        self.timer.start()

        # Refresca el visualizador cada 0.12s
        self.visual_timer = QtCore.QTimer(self)
        self.visual_timer.setInterval(120)
        self.visual_timer.timeout.connect(self.visualizer.update_bars)
        self.visual_timer.start()

    # ==================
    # Búsqueda en YouTube
    # ==================
    def do_search(self):
        query = self.search_input.text().strip()
        if not query:
            return
        self.results_list.clear()

        # Ejecutamos búsqueda en un hilo aparte para no congelar la interfaz
        threading.Thread(target=self._search_thread, args=(query,), daemon=True).start()

    def _search_thread(self, query):
        try:
            key = f'ytsearch10:{query}'  # Buscar los 10 primeros resultados
            info = self.ydl.extract_info(key, download=False)
            entries = info.get('entries', [])
            self.results = entries
            # Llamamos a la UI para mostrar resultados
            QtCore.QMetaObject.invokeMethod(self, '_populate_results', QtCore.Qt.QueuedConnection)
        except Exception as e:
            print('Search error', e)

    @QtCore.pyqtSlot()
    def _populate_results(self):
        self.results_list.clear()
        for e in self.results:
            title = e.get('title')
            duration = e.get('duration')
            m, s = divmod(duration or 0, 60)
            h, m = divmod(m, 60)
            dur = f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
            item = QtWidgets.QListWidgetItem(f"{title} — {dur}")
            item.setData(QtCore.Qt.UserRole, e)
            self.results_list.addItem(item)

    # Añadir canción desde resultados a la playlist
    def add_from_result(self, item):
        info = item.data(QtCore.Qt.UserRole)
        threading.Thread(target=self._fetch_entry_and_add, args=(info.get('webpage_url'),), daemon=True).start()

    def _fetch_entry_and_add(self, url):
        try:
            info = self.ydl.extract_info(url, download=False)
            track = Track(info)
            self.playlist.append(track)
            QtCore.QMetaObject.invokeMethod(self, '_refresh_playlist', QtCore.Qt.QueuedConnection)
        except Exception as e:
            print('Error fetch entry', e)

    @QtCore.pyqtSlot()
    def _refresh_playlist(self):
        self.playlist_list.clear()
        for idx, t in enumerate(self.playlist):
            item = QtWidgets.QListWidgetItem(f"{idx+1}. {t.title} — {t.pretty_duration()}")
            item.setData(QtCore.Qt.UserRole, idx)
            self.playlist_list.addItem(item)

    # ==================
    # Reproducción
    # ==================
    def play_from_playlist(self, item):
        idx = item.data(QtCore.Qt.UserRole)
        self.play_index(idx)

    def play_index(self, idx):
        if idx < 0 or idx >= len(self.playlist):
            return
        self.current_index = idx
        track = self.playlist[idx]

        # Cargar miniatura en un hilo
        threading.Thread(target=self._load_thumbnail, args=(track.thumbnail,), daemon=True).start()

        # Reproducir audio con VLC
        if not track.audio_url:
            QtWidgets.QMessageBox.warning(self, 'Error', 'No se pudo obtener URL de audio para este track')
            return
        media = self.vlc_instance.media_new(track.audio_url)
        self.player.set_media(media)
        self.player.play()
        self.play_btn.setText('⏸')

    def _load_thumbnail(self, url):
        try:
            r = requests.get(url, timeout=8)
            r.raise_for_status()
            img = QtGui.QImage.fromData(r.content)
            pix = QtGui.QPixmap.fromImage(img)
            pix = pix.scaled(self.thumbnail_label.size(), QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
            def setpix():
                self.thumbnail_label.setPixmap(pix)
            QtCore.QMetaObject.invokeMethod(self, setpix, QtCore.Qt.QueuedConnection)
        except Exception:
            pass

    def play_pause(self):
        if self.player.is_playing():
            self.player.pause()
            self.play_btn.setText('▶')
        else:
            state = self.player.get_state()
            if state in (vlc.State.NothingSpecial, vlc.State.Stopped, vlc.State.Ended) and self.current_index == -1 and self.playlist:
                self.play_index(0)
                return
            self.player.play()
            self.play_btn.setText('⏸')

    def stop(self):
        self.player.stop()
        self.play_btn.setText('▶')

    def next(self):
        if self.current_index + 1 < len(self.playlist):
            self.play_index(self.current_index + 1)

    def prev(self):
        if self.current_index - 1 >= 0:
            self.play_index(self.current_index - 1)

    def set_volume(self, val):
        self.player.audio_set_volume(int(val))

    def seek(self, pos):
        # Posición de 0-1000 (convertida a porcentaje del track)
        if self.player.get_state() in (vlc.State.Playing, vlc.State.Paused):
            self.player.set_position(pos / 1000.0)

    # Actualiza UI cada 0.5s
    def poll(self):
        try:
            length = self.player.get_length()  # duración en ms
            if length > 0:
                pos = self.player.get_time()  # tiempo actual en ms
                fraction = pos / length
                self.position_slider.blockSignals(True)
                self.position_slider.setValue(int(fraction * 1000))
                self.position_slider.blockSignals(False)

                cur_s = int(pos/1000)
                dur_s = int(length/1000)
                def fmt(s):
                    m, ss = divmod(s, 60)
                    h, m = divmod(m, 60)
                    return f"{h}:{m:02d}:{ss:02d}" if h else f"{m}:{ss:02d}"
                self.time_label.setText(f"{fmt(cur_s)} / {fmt(dur_s)}")
            else:
                self.time_label.setText('--:-- / --:--')

            # Si terminó, pasamos a la siguiente canción
            if self.player.get_state() == vlc.State.Ended:
                self.next()
        except Exception:
            pass


# ==================
# Visualizador simple
# ==================
# Este widget dibuja barras animadas (no es FFT real, solo aleatorio para el efecto visual).
class VisualizerWidget(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.bars = [0]*32

    def update_bars(self):
        for i in range(len(self.bars)):
            change = random.randint(-3, 8)
            self.bars[i] = max(0, min(100, self.bars[i] + change))
        self.update()

    def paintEvent(self, event):
        qp = QtGui.QPainter(self)
        rect = self.rect()
        qp.fillRect(rect, QtGui.QColor('#111'))
        w = rect.width() / len(self.bars)
        for i, v in enumerate(self.bars):
            h = (v/100.0)*rect.height()
            x = i*w
            qp.setBrush(QtGui.QColor(30 + i*5, 120, 200))
            qp.setPen(QtCore.Qt.NoPen)
            qp.drawRect(int(x+2), int(rect.height()-h), int(w-4), int(h))


# ==================
# Punto de entrada
# ==================
def main():
    app = QtWidgets.QApplication(sys.argv)
    player = HarmonyPlayer()
    player.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()

#PRUEBA PUSH

