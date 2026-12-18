from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QKeyEvent
from PyQt6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout

from app.ui.components.select_field import SelectDialog

LEGEND_CONFIRM = "Enter Sim | Esc Não"


class ConfirmDialog(SelectDialog):
    """
    A yes/no question over the application window: Enter answers yes, ESC answers no, nothing else does.

    It is the overlay of the select dialog (child of the window, dark backdrop, centered panel, keyboard
    capture, focus given back when it closes) with its own panel and keys. `confirmed` fires on yes; `finished`
    fires on either answer (1 accepted, 0 rejected), like a QDialog. The owner opens it with `open()`.
    """

    confirmed = pyqtSignal()

    def __init__(self, title: str, message: str, parent=None):
        self.message_text = message
        super().__init__(title, [], None, parent=parent)

    # ── Construction (replaces the list of the select dialog) ────────────────

    def _build(self):
        panel = QFrame()
        panel.setObjectName("selectPanel")
        panel.setMinimumWidth(560)
        panel.setMaximumWidth(900)
        panel.setStyleSheet("#selectPanel { background-color: black; border: 2px solid #555555; }")
        self.panel = panel
        centered = QGridLayout(self)
        centered.setContentsMargins(0, 0, 0, 0)
        centered.addWidget(panel, 0, 0, Qt.AlignmentFlag.AlignCenter)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(8)

        title = QLabel(self.title_text)
        title_font = QFont("Arial", 28)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setStyleSheet("color: white;")
        layout.addWidget(title)
        self.title_label = title

        message = QLabel(self.message_text)
        message.setFont(QFont("Arial", 18))
        message.setStyleSheet("color: #CCCCCC;")
        message.setWordWrap(True)
        layout.addWidget(message)
        self.message_label = message

        layout.addWidget(self._separator())
        legend = QLabel(LEGEND_CONFIRM)
        legend.setFont(QFont("Arial", 14))
        legend.setStyleSheet("color: gray;")
        legend.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(legend)
        self.legend_label = legend

    def _refresh(self):
        """Nothing to redraw: there is no list."""

    # ── Keys ─────────────────────────────────────────────────────────────────

    def keyPressEvent(self, event: QKeyEvent):
        event.accept()  # whatever the key, it stays here: no screen, shortcut or event marker sees it
        if event.isAutoRepeat():
            return
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.accept()
            self.confirmed.emit()
        elif key == Qt.Key.Key_Escape:
            self.reject()
