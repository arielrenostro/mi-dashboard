from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Optional, Union

from PyQt6.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QKeyEvent
from PyQt6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget

SINGLE_INDICATOR = "▾"
MULTI_INDICATOR = "☑"
NO_VALUE = "--"

LEGEND_SINGLE = "↑↓ Navegar | Enter Selecionar | Esc Cancelar"
LEGEND_MULTI = "↑↓ Navegar | Espaço Marcar | Enter Confirmar | Esc Cancelar"

# The dialog never shows more rows than this; a longer list scrolls with the cursor.
VISIBLE_ROWS = 8

_FOCUSED_STYLE = "border: 2px solid #1E90FF; background-color: rgba(30, 144, 255, 0.2); padding: 2px 8px;"
_UNFOCUSED_STYLE = "border: 2px solid transparent; background-color: transparent; padding: 2px 8px;"
_CURSOR_ROW_STYLE = (
    "color: white; border: 2px solid #1E90FF; background-color: rgba(30, 144, 255, 0.2); padding: 4px 10px;"
)
_ROW_STYLE = "color: #AAAAAA; border: 2px solid transparent; background-color: transparent; padding: 4px 10px;"


@dataclass(frozen=True)
class SelectItem:
    """One alternative of a select field: the value the owner gets, the text shown, an optional marker after it."""
    value: Any
    label: str
    marker: str = ""

    @property
    def text(self) -> str:
        return f"{self.label} {self.marker}" if self.marker else self.label


ItemsSource = Union[list, Callable[[], list]]


class SelectDialog(QWidget):
    """
    The modal list of a select field: title, optional description, the items one below the other and a legend.

    It is an overlay inside the application window, never a window of its own: while open it covers the whole
    parent with a dark translucent backdrop and shows its panel centered on top. It owns the keyboard while open
    (it takes the focus and accepts every key, so nothing reaches the window under it) and tells the owner what
    was chosen through `chosen`, only when it differs from what the field held. `finished` fires when it closes
    (1 accepted, 0 rejected), like a QDialog.
    """

    # The value (single choice) or the list of values in item order (multiple choice).
    chosen = pyqtSignal(object)
    finished = pyqtSignal(int)

    def __init__(self, title: str, items: list, current: Any, multi: bool = False, description: str = "",
                 parent=None):
        super().__init__(parent)
        self.setObjectName("selectBackdrop")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("#selectBackdrop { background-color: rgba(0, 0, 0, 170); }")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._previous_focus: Optional[QWidget] = None
        self._open = False
        self.hide()

        self._items = list(items)
        self._multi = multi
        self._initial = self._initial_values(current)
        self._initial_single = None if multi else current
        self._checked = [item.value in self._initial for item in self._items] if multi else []
        self._cursor = 0
        if not multi:
            self._cursor = next((i for i, item in enumerate(self._items) if item.value == current), 0)
        self._top = 0
        self._scroll_to_cursor()

        self.title_text = title
        self.description_text: Optional[str] = description or None
        self.legend_text = LEGEND_MULTI if multi else LEGEND_SINGLE
        self._build()
        self._refresh()

    # ── Construction ─────────────────────────────────────────────────────────

    def _initial_values(self, current) -> list:
        """The values checked when a multiple choice opens, in item order."""
        if not self._multi:
            return []
        wanted = set(current or [])
        return [item.value for item in self._items if item.value in wanted]

    def _build(self):
        panel = QFrame()
        panel.setObjectName("selectPanel")
        panel.setMinimumWidth(560)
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

        self.description_label: Optional[QLabel] = None
        if self.description_text:
            description = QLabel(self.description_text)
            description.setFont(QFont("Arial", 16))
            description.setStyleSheet("color: #AAAAAA;")
            description.setWordWrap(True)
            layout.addWidget(description)
            self.description_label = description

        layout.addWidget(self._separator())
        self.up_label = self._arrow_label("▲")
        layout.addWidget(self.up_label)
        self.row_labels: list = []
        for _ in range(min(len(self._items), VISIBLE_ROWS)):
            label = QLabel()
            label.setFont(QFont("Arial", 22))
            self.row_labels.append(label)
            layout.addWidget(label)
        self.down_label = self._arrow_label("▼")
        layout.addWidget(self.down_label)
        layout.addWidget(self._separator())

        legend = QLabel(self.legend_text)
        legend.setFont(QFont("Arial", 14))
        legend.setStyleSheet("color: gray;")
        legend.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(legend)
        self.legend_label = legend

    @staticmethod
    def _separator() -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFixedHeight(1)
        line.setStyleSheet("background-color: #333333; border: none;")
        return line

    @staticmethod
    def _arrow_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setFont(QFont("Arial", 12))
        label.setStyleSheet("color: gray;")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        policy = label.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        label.setSizePolicy(policy)
        return label

    # ── State (also read by the tests) ───────────────────────────────────────

    @property
    def cursor(self) -> int:
        return self._cursor

    @property
    def checked(self) -> list:
        """The values currently checked, in item order (multiple choice)."""
        return [item.value for item, on in zip(self._items, self._checked) if on]

    def row_texts(self) -> list:
        """The text of the rows on screen, from the first visible one."""
        return [self._row_text(index) for index in self._visible_indexes()]

    def _visible_indexes(self) -> range:
        return range(self._top, min(self._top + VISIBLE_ROWS, len(self._items)))

    def _row_text(self, index: int) -> str:
        item = self._items[index]
        if self._multi:
            prefix = "☑ " if self._checked[index] else "☐ "
        else:
            prefix = "● " if item.value == self._initial_single else "  "
        return prefix + item.text

    def _refresh(self):
        indexes = self._visible_indexes()
        for label, index in zip(self.row_labels, indexes):
            label.setText(self._row_text(index))
            label.setStyleSheet(_CURSOR_ROW_STYLE if index == self._cursor else _ROW_STYLE)
        self.up_label.setVisible(self._top > 0)
        self.down_label.setVisible(self._top + VISIBLE_ROWS < len(self._items))

    # ── Keys ─────────────────────────────────────────────────────────────────

    def keyPressEvent(self, event: QKeyEvent):
        event.accept()  # whatever the key, it stays here: no screen, shortcut or event marker sees it
        key = event.key()
        if key == Qt.Key.Key_Up:
            self._move(-1)
        elif key == Qt.Key.Key_Down:
            self._move(+1)
        elif event.isAutoRepeat():
            return
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm()
        elif key == Qt.Key.Key_Escape:
            self.reject()
        elif key == Qt.Key.Key_Space and self._multi and self._items:
            self._checked[self._cursor] = not self._checked[self._cursor]
            self._refresh()

    def keyReleaseEvent(self, event: QKeyEvent):
        event.accept()

    def _move(self, delta: int):
        if not self._items:
            return
        self._cursor = (self._cursor + delta) % len(self._items)
        self._scroll_to_cursor()
        self._refresh()

    def _scroll_to_cursor(self):
        if self._cursor < self._top:
            self._top = self._cursor
        elif self._cursor >= self._top + VISIBLE_ROWS:
            self._top = self._cursor - VISIBLE_ROWS + 1

    def _confirm(self):
        if not self._items:
            self.reject()
            return
        if self._multi:
            result, previous = self.checked, self._initial
        else:
            result, previous = self._items[self._cursor].value, self._initial_single
        self.accept()
        if result != previous:
            self.chosen.emit(result)

    # ── Overlay ──────────────────────────────────────────────────────────────

    def open(self):
        """Show the overlay over the whole parent and take the keyboard; it does not block."""
        self._open = True
        parent = self.parentWidget()
        if parent is not None:
            self._previous_focus = parent.window().focusWidget()
            parent.installEventFilter(self)
            self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        self._keep_errors_on_top()
        self.setFocus(Qt.FocusReason.PopupFocusReason)

    def accept(self):
        self._close(1)

    def reject(self):
        self._close(0)

    def _close(self, result: int):
        if not self._open:
            return
        self._open = False
        parent = self.parentWidget()
        if parent is not None:
            parent.removeEventFilter(self)
        self.hide()
        self._restore_focus()
        self.finished.emit(result)

    def _restore_focus(self):
        """Give the keyboard back to the widget that had it (or to the window) once the overlay is gone."""
        previous, self._previous_focus = self._previous_focus, None
        parent = self.parentWidget()
        try:
            if previous is not None and previous.isVisible():
                previous.setFocus(Qt.FocusReason.OtherFocusReason)
            elif parent is not None:
                parent.window().setFocus(Qt.FocusReason.OtherFocusReason)
        except RuntimeError:  # the widget was deleted meanwhile
            if parent is not None:
                parent.window().setFocus(Qt.FocusReason.OtherFocusReason)

    def _keep_errors_on_top(self):
        """A connection error shown while the dialog is open stays above it (it never takes the focus)."""
        parent = self.parentWidget()
        if parent is None:
            return
        for overlay in parent.findChildren(QWidget, "errorOverlay"):
            if overlay.isVisible():
                overlay.raise_()

    def eventFilter(self, watched, event):
        """Keep covering the parent when the application window is resized."""
        if watched is self.parentWidget() and event.type() == QEvent.Type.Resize and self._open:
            self.setGeometry(watched.rect())
        return super().eventFilter(watched, event)

    def focusNextPrevChild(self, next_child: bool) -> bool:
        return False  # Tab stays here too

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        # The overlay owns the keyboard while it is up: take it back if something else got it.
        if self._open and event.reason() not in (
            Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason, Qt.FocusReason.OtherFocusReason,
        ):
            QTimer.singleShot(0, self._regain_focus)

    def _regain_focus(self):
        if self._open and not self.hasFocus():
            self.setFocus(Qt.FocusReason.OtherFocusReason)


class SelectField(QLabel):
    """
    A value picked from a list. It shows the current choice and an indicator that tells the user it opens a list
    (`▾` for one choice, `☑` for several); Enter, routed here by the owner screen, opens the SelectDialog.
    The owner provides the items (a list, or a callable read every time the dialog opens) and applies `changed`.
    """

    # The new value (single choice) or the list of values in item order (multiple choice).
    changed = pyqtSignal(object)

    def __init__(self, title: str, items: ItemsSource, value: Any = None, multi: bool = False,
                 description: str = "", parent=None):
        super().__init__(parent)
        self.title = title
        self.description = description
        self.multi = multi
        self._items_source = items
        self._value = list(value or []) if multi else value
        self.dialog: Optional[SelectDialog] = None
        self._focused = False
        self.set_focused(False)
        self.refresh()

    # ── Value ────────────────────────────────────────────────────────────────

    @property
    def value(self):
        return list(self._value) if self.multi else self._value

    def set_value(self, value):
        """Set the value from the owner (nothing is emitted) and redraw."""
        self._value = list(value or []) if self.multi else value
        self.refresh()

    def items(self) -> list:
        source = self._items_source
        return list(source() if callable(source) else source)

    def display_text(self) -> str:
        items = self.items()
        if self.multi:
            chosen = set(self._value)
            text = ", ".join(item.label for item in items if item.value in chosen) or NO_VALUE
            return f"{text} {MULTI_INDICATOR}"
        item = next((item for item in items if item.value == self._value), None)
        return f"{item.text if item else NO_VALUE} {SINGLE_INDICATOR}"

    def refresh(self):
        self.setText(self.display_text())

    # ── Focus ────────────────────────────────────────────────────────────────

    @property
    def focused(self) -> bool:
        return self._focused

    def set_focused(self, focused: bool):
        self._focused = focused
        self.setStyleSheet(_FOCUSED_STYLE if focused else _UNFOCUSED_STYLE)

    # ── Dialog ───────────────────────────────────────────────────────────────

    def handle_key(self, event: QKeyEvent) -> bool:
        """Offer a key press of the screen to the field: Enter opens the dialog. Returns whether it was used."""
        if event.isAutoRepeat() or event.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return False
        return self.open_dialog()

    def open_dialog(self) -> bool:
        """Open the selection dialog with the items as they are now. Returns False when there is nothing to pick."""
        if self.dialog is not None:
            return False
        items = self.items()
        if not items:
            return False
        dialog = SelectDialog(self.title, items, self._value, self.multi, self.description, parent=self.window())
        dialog.chosen.connect(self._on_chosen)
        dialog.finished.connect(lambda _result: self._dialog_closed())
        self.dialog = dialog
        dialog.open()
        return True

    def _dialog_closed(self):
        dialog, self.dialog = self.dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def _on_chosen(self, value):
        self._value = list(value) if self.multi else value
        self.refresh()
        self.changed.emit(self.value)
