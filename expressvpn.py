import os
import sys
from functools import partial

from PySide6 import QtCore, QtGui, QtWidgets

from utils import (
    activate_command,
    check_connection,
    check_daemon,
    check_expressvpn,
    connect_command,
    disconnect_command,
    get_active_location,
    get_location_key,
    get_locations_list,
    get_protocol_list,
    get_preferences_dict,
    get_settings,
    is_activated,
    is_connected,
    set_network_lock,
    set_protocol,
    set_settings,
    set_preference,
    set_auto_connect,
    set_block_ads,
    set_block_adult,
    set_block_all,
    set_block_malicious,
    set_block_trackers,
    set_desktop_notifications,
    set_disable_ipv6,
    set_lightway_cipher,
    set_send_diagnostics,
    start_expressvpn_service,
    check_and_start_daemon,
    RepeatingTimer,
)

DIR = os.path.dirname(os.path.abspath(__file__))
ICON = os.path.join(DIR, "assets/icon.png")
ICON_ACTIVE = os.path.join(DIR, "assets/icon_active.png")
LOGO = os.path.join(DIR, "assets/logo.png")
SETTINGS = os.path.join(DIR, "settings.dat")
TITLE = "ExpressVPN GUI"
UPDATE_INTERVAL = 2


class AppForm(QtWidgets.QMainWindow):
    def __init__(self, configure=False):
        super(AppForm, self).__init__()
        # Create System tray elements
        self.tray = QtWidgets.QSystemTrayIcon()
        self.tray_menu = QtWidgets.QMenu()
        self.tray_quit = QtGui.QAction("Quit", self)
        self.tray_status = QtGui.QAction("Disconnected", self)
        # Create UI elements
        self.connect_button = QtWidgets.QPushButton()
        self.layout = QtWidgets.QVBoxLayout()
        self.location_label = QtWidgets.QLabel()
        self.location_combo = QtWidgets.QComboBox()
        self.logo = QtGui.QPixmap(LOGO)
        self.network_lock_combo = QtWidgets.QComboBox()
        self.widget = QtWidgets.QWidget()
        self.logo_label = QtWidgets.QLabel(self.widget)
        self.options_group = QtWidgets.QGroupBox()
        self.protocol_label = QtWidgets.QLabel()
        self.protocol_combo = QtWidgets.QComboBox()
        self.preferences_button = QtWidgets.QPushButton()
        self.thread = None
        self.update_timer = QtCore.QTimer()
        self.block_update_ui = False
        self.block_update_event = False
        self.updates = {}
        self.error_window = PopUpWindow()
        # Configure App
        if configure:
            self.configure()

    def configure(self):
        # System tray
        self.tray.setIcon(QtGui.QIcon(ICON))
        self.tray.setToolTip(TITLE)
        self.tray.setVisible(True)
        self.tray_quit.triggered.connect(self._close_event)
        self.tray_menu.addAction(self.tray_status)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction(self.tray_quit)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._focus_event)
        # Main UI
        self.setWindowTitle(TITLE)
        self.setFixedSize(QtCore.QSize(400, 540))
        self.setWindowIcon(QtGui.QIcon(ICON))
        self._create_horizontal_buttons()
        self.connect_button.setFixedHeight(48)
        self.network_lock_combo.setFixedHeight(32)
        self.network_lock_combo.addItems(["default", "strict", "off"])
        self.network_lock_combo.currentTextChanged.connect(self._network_lock_change)
        self.protocol_label.setText("Protocol and network lock:")
        self.protocol_label.setAlignment(QtCore.Qt.AlignCenter)
        self.protocol_combo.setFixedHeight(32)
        self.protocol_combo.addItems(get_protocol_list())
        self.protocol_combo.currentTextChanged.connect(self._protocol_change)
        self.preferences_button.setText("Preferences")
        self.preferences_button.setFixedHeight(32)
        self.preferences_button.clicked.connect(self._open_preferences)
        self.location_label.setText("Select location:")
        self.location_label.setAlignment(QtCore.Qt.AlignCenter)
        self.location_combo.setFixedHeight(32)
        self.location_combo.addItems(get_locations_list())
        self.logo_label.setScaledContents(True)
        self.logo_label.setPixmap(self.logo)
        self.logo_label.setGeometry(QtCore.QRect(60, 40, 280, 200))
        self.layout.addWidget(self.protocol_label)
        self.layout.addWidget(self.options_group)
        self.layout.addWidget(self.location_label)
        self.layout.addWidget(self.location_combo)
        self.layout.addWidget(self.connect_button)
        self.layout.addWidget(self.preferences_button)
        self.layout.setContentsMargins(40, 260, 40, 40)
        self.widget.setLayout(self.layout)
        self.setCentralWidget(self.widget)
        last_location = get_settings(SETTINGS) or self.location_combo.currentText()
        self.location_combo.setCurrentIndex(
            self.location_combo.findText(last_location, QtCore.Qt.MatchFixedString)
        )
        # Update UI
        self._update_event()
        self._update_ui()
        self.thread = RepeatingTimer(UPDATE_INTERVAL, self._update_event)
        self.thread.start()
        self.update_timer.timeout.connect(self._update_ui)
        self.update_timer.setInterval(UPDATE_INTERVAL * 1000)
        self.update_timer.start()

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def _create_horizontal_buttons(self):
        layout = QtWidgets.QHBoxLayout()
        layout.addWidget(self.protocol_combo)
        layout.addWidget(self.network_lock_combo)
        layout.setContentsMargins(0, 0, 0, 0)
        self.options_group.setLayout(layout)
        self.options_group.setFlat(True)
        self.options_group.setObjectName("OptionsGroup")
        self.options_group.setStyleSheet("#OptionsGroup{border:0;}")

    def _network_lock_change(self):
        self.block_update_ui = True
        set_network_lock(self.network_lock_combo.currentText())
        self.block_update_ui = False
        self._update_event()

    def _protocol_change(self):
        self.block_update_ui = True
        set_protocol(self.protocol_combo.currentText())
        self.block_update_ui = False
        self._update_event()

    def _open_preferences(self):
        """Open the preferences window"""
        preferences_window = PreferencesWindow(main_form=self)
        preferences_window.exec()

    def _connect_vpn(self, force_location=False):
        if not force_location:
            location = self.location_combo.currentText()
        else:
            location = force_location
        self.connect_button.setText("Connecting...")
        self.connect_button.setDisabled(True)
        self.network_lock_combo.setDisabled(True)
        self.protocol_combo.setDisabled(True)
        self.location_combo.setDisabled(True)
        self.repaint()
        self.block_update_ui = True
        connect_command(get_location_key(location))

        while not self.updates["active_location"]:
            pass

        self.block_update_ui = False
        self._update_event()

    def _disconnect_vpn(self):
        self.connect_button.setText("Disconnecting...")
        self.connect_button.setDisabled(True)
        self.repaint()
        self.block_update_ui = True
        disconnect_command()

        while self.updates["active_location"]:
            pass

        self.block_update_ui = False
        self._update_event()

    def _update_ui(self):
        if self.block_update_ui:
            return True

        err_type = self.updates.get("error_type")
        if err_type:
            self.block_update_ui = True
            self.block_update_event = True
            self.get_error_window(err_type, update=True)
            self.error_window.show()

        try:
            self.connect_button.clicked.disconnect()
        except RuntimeError:
            pass
        try:
            self.tray_status.triggered.disconnect()
        except RuntimeError:
            pass

        active_location = self.updates.get("active_location")
        preferences = self.updates.get("preferences")

        if preferences:
            self.network_lock_combo.setCurrentIndex(
                self.network_lock_combo.findText(
                    preferences["network_lock"], QtCore.Qt.MatchFixedString
                )
            )
            self.protocol_combo.setCurrentIndex(
                self.protocol_combo.findText(
                    preferences["preferred_protocol"], QtCore.Qt.MatchFixedString
                )
            )
        self.connect_button.setDisabled(False)

        if not active_location:
            location = self.updates.get("location")
            self.connect_button.setText("Connect")
            self.connect_button.clicked.connect(self._connect_vpn)
            self.network_lock_combo.setDisabled(False)
            self.protocol_combo.setDisabled(False)
            self.location_combo.setDisabled(False)
            self.tray_status.setText(f"Reconnect - {location}")
            connect_vpn = partial(self._connect_vpn, force_location=location)
            self.tray_status.triggered.connect(connect_vpn)
            self.tray.setIcon(QtGui.QIcon(ICON))
        else:
            self.connect_button.setText("Disconnect")
            self.connect_button.clicked.connect(self._disconnect_vpn)
            self.location_combo.setCurrentIndex(
                self.location_combo.findText(
                    active_location, QtCore.Qt.MatchFixedString
                )
            )
            self.network_lock_combo.setDisabled(True)
            self.protocol_combo.setDisabled(True)
            self.location_combo.setDisabled(True)
            self.tray_status.setText(f"Disconnect: {self.location_combo.currentText()}")
            self.tray_status.triggered.connect(self._disconnect_vpn)
            self.tray.setIcon(QtGui.QIcon(ICON_ACTIVE))
            set_settings(SETTINGS, self.location_combo.currentText())

        self.repaint()

    @staticmethod
    def check_errors(update=False):
        if not update and not check_connection():
            return "internet_connection_error"
        if not check_expressvpn():
            return "expressvpn_error"
        if not check_daemon():
            # Try to start daemon automatically
            if check_and_start_daemon():
                # Daemon started successfully, no error
                return None
            else:
                return "expressvpn_daemon_error"
        if not is_activated():
            return "expressvpn_activation_error"

    def get_error_window(self, error, update=False):
        if error == "internet_connection_error":
            self.error_window.action = "quit"
            self.error_window.message_box("Please check your internet connection")
            return

        if error == "expressvpn_error":
            self.error_window.action = "quit"
            self.error_window.message_box(
                "Please install expressvpn in order to use GUI"
            )
            return

        if error == "expressvpn_daemon_error":
            self.error_window.action = "quit"
            self.error_window.message_box(
                "Please make sure that expressvpn daemon is running"
            )
            return

        if error == "expressvpn_activation_error":
            if not update:
                self.error_window.action = "quit"
                self.error_window.main_form = self
                self.error_window.activation_box()
            else:
                self.error_window.action = "quit"
                self.error_window.message_box(
                    "Please restart the GUI in order to activate expressvpn"
                )
            return

    def _update_event(self):
        if self.block_update_event:
            return

        err_type = self.check_errors(update=True)
        if err_type:
            self.updates["error_type"] = err_type
            self.thread.cancel()
            return

        active_location = get_active_location()
        preferences = get_preferences_dict()
        location = get_settings(SETTINGS) or self.location_combo.currentText()
        self.updates = {
            "active_location": active_location,
            "preferences": preferences,
            "location": location,
        }

    def _close_event(self):
        self.block_update_event = True
        self.thread.cancel()
        if is_connected():
            disconnect_command()
        exit()

    def _focus_event(self):
        self.show()
        self.setFocus()
        self.activateWindow()
        self.raise_()


class PreferencesWindow(QtWidgets.QDialog):
    def __init__(self, main_form=None):
        super(PreferencesWindow, self).__init__()
        self.main_form = main_form
        self.preferences = {}
        self._configure()
        self._create_ui()
        self._load_preferences()

    def _configure(self):
        self.setWindowTitle("ExpressVPN Preferences")
        self.setWindowIcon(QtGui.QIcon(ICON))
        self.setFixedSize(QtCore.QSize(500, 600))
        self.setModal(True)

    def _create_ui(self):
        layout = QtWidgets.QVBoxLayout()

        # Title
        title_label = QtWidgets.QLabel("ExpressVPN Preferences")
        title_label.setAlignment(QtCore.Qt.AlignCenter)
        title_label.setStyleSheet("font-size: 16px; font-weight: bold; margin: 10px;")
        layout.addWidget(title_label)

        # Scroll area for preferences
        scroll_area = QtWidgets.QScrollArea()
        scroll_widget = QtWidgets.QWidget()
        scroll_layout = QtWidgets.QVBoxLayout()

        # Connection preferences group
        connection_group = QtWidgets.QGroupBox("Connection")
        connection_layout = QtWidgets.QVBoxLayout()

        self.auto_connect_checkbox = QtWidgets.QCheckBox("Auto-connect on startup")
        connection_layout.addWidget(self.auto_connect_checkbox)

        self.disable_ipv6_checkbox = QtWidgets.QCheckBox("Disable IPv6")
        connection_layout.addWidget(self.disable_ipv6_checkbox)

        connection_group.setLayout(connection_layout)
        scroll_layout.addWidget(connection_group)

        # Security preferences group
        security_group = QtWidgets.QGroupBox("Security & Privacy")
        security_layout = QtWidgets.QVBoxLayout()

        self.block_ads_checkbox = QtWidgets.QCheckBox("Block ads")
        security_layout.addWidget(self.block_ads_checkbox)

        self.block_trackers_checkbox = QtWidgets.QCheckBox("Block trackers")
        security_layout.addWidget(self.block_trackers_checkbox)

        self.block_malicious_checkbox = QtWidgets.QCheckBox("Block malicious sites")
        security_layout.addWidget(self.block_malicious_checkbox)

        self.block_adult_checkbox = QtWidgets.QCheckBox("Block adult content")
        security_layout.addWidget(self.block_adult_checkbox)

        self.block_all_checkbox = QtWidgets.QCheckBox("Block all content")
        security_layout.addWidget(self.block_all_checkbox)

        security_group.setLayout(security_layout)
        scroll_layout.addWidget(security_group)

        # Protocol preferences group
        protocol_group = QtWidgets.QGroupBox("Protocol Settings")
        protocol_layout = QtWidgets.QVBoxLayout()

        # Lightway cipher
        cipher_layout = QtWidgets.QHBoxLayout()
        cipher_label = QtWidgets.QLabel("Lightway Cipher:")
        self.cipher_combo = QtWidgets.QComboBox()
        self.cipher_combo.addItems(["auto", "aes", "chacha20"])
        cipher_layout.addWidget(cipher_label)
        cipher_layout.addWidget(self.cipher_combo)
        protocol_layout.addLayout(cipher_layout)

        protocol_group.setLayout(protocol_layout)
        scroll_layout.addWidget(protocol_group)

        # Notifications preferences group
        notifications_group = QtWidgets.QGroupBox("Notifications")
        notifications_layout = QtWidgets.QVBoxLayout()

        self.desktop_notifications_checkbox = QtWidgets.QCheckBox("Desktop notifications")
        notifications_layout.addWidget(self.desktop_notifications_checkbox)

        notifications_group.setLayout(notifications_layout)
        scroll_layout.addWidget(notifications_group)

        # Diagnostics preferences group
        diagnostics_group = QtWidgets.QGroupBox("Diagnostics")
        diagnostics_layout = QtWidgets.QVBoxLayout()

        self.send_diagnostics_checkbox = QtWidgets.QCheckBox("Send diagnostics data")
        diagnostics_layout.addWidget(self.send_diagnostics_checkbox)

        diagnostics_group.setLayout(diagnostics_layout)
        scroll_layout.addWidget(diagnostics_group)

        scroll_widget.setLayout(scroll_layout)
        scroll_area.setWidget(scroll_widget)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)

        # Buttons
        button_layout = QtWidgets.QHBoxLayout()

        self.apply_button = QtWidgets.QPushButton("Apply")
        self.apply_button.clicked.connect(self._apply_preferences)

        self.cancel_button = QtWidgets.QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.close)

        self.ok_button = QtWidgets.QPushButton("OK")
        self.ok_button.clicked.connect(self._ok_clicked)

        button_layout.addWidget(self.apply_button)
        button_layout.addWidget(self.cancel_button)
        button_layout.addWidget(self.ok_button)

        layout.addLayout(button_layout)
        self.setLayout(layout)

    def _load_preferences(self):
        """Load current preferences from ExpressVPN"""
        try:
            self.preferences = get_preferences_dict()

            # Set checkbox states based on current preferences
            self.auto_connect_checkbox.setChecked(self.preferences.get("auto_connect", "false") == "true")
            self.disable_ipv6_checkbox.setChecked(self.preferences.get("disable_ipv6", "true") == "true")
            self.block_ads_checkbox.setChecked(self.preferences.get("block_ads", "false") == "true")
            self.block_trackers_checkbox.setChecked(self.preferences.get("block_trackers", "true") == "true")
            self.block_malicious_checkbox.setChecked(self.preferences.get("block_malicious", "true") == "true")
            self.block_adult_checkbox.setChecked(self.preferences.get("block_adult", "false") == "true")
            self.block_all_checkbox.setChecked(self.preferences.get("block_all", "false") == "true")
            self.desktop_notifications_checkbox.setChecked(self.preferences.get("desktop_notifications", "true") == "true")
            self.send_diagnostics_checkbox.setChecked(self.preferences.get("send_diagnostics", "false") == "true")

            # Set cipher combo
            current_cipher = self.preferences.get("lightway_cipher", "auto")
            cipher_index = self.cipher_combo.findText(current_cipher)
            if cipher_index >= 0:
                self.cipher_combo.setCurrentIndex(cipher_index)

        except Exception as e:
            print(f"Error loading preferences: {e}")

    def _apply_preferences(self):
        """Apply the current preference settings"""
        try:
            # Apply all preferences
            set_auto_connect(self.auto_connect_checkbox.isChecked())
            set_disable_ipv6(self.disable_ipv6_checkbox.isChecked())
            set_block_ads(self.block_ads_checkbox.isChecked())
            set_block_trackers(self.block_trackers_checkbox.isChecked())
            set_block_malicious(self.block_malicious_checkbox.isChecked())
            set_block_adult(self.block_adult_checkbox.isChecked())
            set_block_all(self.block_all_checkbox.isChecked())
            set_desktop_notifications(self.desktop_notifications_checkbox.isChecked())
            set_send_diagnostics(self.send_diagnostics_checkbox.isChecked())
            set_lightway_cipher(self.cipher_combo.currentText())

            # Update main form if available
            if self.main_form:
                self.main_form._update_event()

        except Exception as e:
            print(f"Error applying preferences: {e}")

    def _ok_clicked(self):
        """Apply preferences and close window"""
        self._apply_preferences()
        self.close()


class PopUpWindow(QtWidgets.QDialog):
    def __init__(self, main_form=None, action="close"):
        super(PopUpWindow, self).__init__()
        self.action = action
        self.main_form = main_form
        self._configure()

    def _configure(self):
        self.setWindowTitle(TITLE)
        self.setWindowIcon(QtGui.QIcon(ICON))
        self.setFixedWidth(400)

    def message_box(self, text):
        layout = QtWidgets.QVBoxLayout()
        button_layout = QtWidgets.QHBoxLayout()
        message_text = QtWidgets.QLabel()
        message_text.setAlignment(QtCore.Qt.AlignCenter)
        message_text.setText(text)
        ok_button = QtWidgets.QPushButton()
        ok_button.setText("OK")
        ok_button.clicked.connect(self.closeEvent)
        button_group = QtWidgets.QGroupBox()
        button_group.setObjectName("PopupButtons")
        button_group.setStyleSheet("#PopupButtons{border:0;}")
        button_layout.addWidget(ok_button)
        button_layout.setContentsMargins(80, 0, 80, 0)
        button_group.setLayout(button_layout)
        button_group.setFlat(True)
        layout.setAlignment(QtCore.Qt.AlignCenter)
        layout.setSpacing(30)
        layout.addWidget(message_text)
        layout.addWidget(button_group)
        layout.setContentsMargins(10, 20, 10, 20)
        self.setLayout(layout)
        self.setFixedHeight(150)

    def activation_box(self):
        def on_ok():
            code = activation_code.text() or "N/A"
            activate_command(code)
            if not is_activated():
                activation_popup = PopUpWindow(action="close")
                activation_popup.message_box("Invalid activation code!")
                activation_popup.show()
                if activation_popup.exec() == QtWidgets.QDialog.Accepted:
                    return
            else:
                self.main_form.configure()
                self.hide()

        layout = QtWidgets.QVBoxLayout()
        button_layout = QtWidgets.QHBoxLayout()
        message_text = QtWidgets.QLabel()
        message_text.setAlignment(QtCore.Qt.AlignCenter)
        message_text.setText("Insert your activation code:")
        activation_code = QtWidgets.QLineEdit()
        activation_code.setEchoMode(QtWidgets.QLineEdit.Password)
        ok_button = QtWidgets.QPushButton()
        ok_button.setText("OK")
        ok_button.clicked.connect(on_ok)
        cancel_button = QtWidgets.QPushButton()
        cancel_button.setText("Cancel")
        cancel_button.clicked.connect(self.closeEvent)
        button_group = QtWidgets.QGroupBox()
        button_group.setObjectName("PopupButtons")
        button_group.setStyleSheet("#PopupButtons{border:0;}")
        button_layout.addWidget(ok_button)
        button_layout.addWidget(cancel_button)
        button_layout.setContentsMargins(80, 0, 80, 0)
        button_group.setLayout(button_layout)
        button_group.setFlat(True)
        layout.setAlignment(QtCore.Qt.AlignCenter)
        layout.setSpacing(10)
        layout.addWidget(message_text)
        layout.addWidget(activation_code)
        layout.addWidget(button_group)
        layout.setContentsMargins(10, 20, 10, 20)
        self.setLayout(layout)
        self.setFixedHeight(150)

    def closeEvent(self, event):
        if event:
            event.ignore()
        if self.action == "close":
            self.hide()
        elif self.action == "quit":
            if is_connected():
                disconnect_command()
            exit()


if __name__ == "__main__":
    # Create the Qt Application
    app = QtWidgets.QApplication(sys.argv)
    app.setDesktopFileName("expressvpn-gui")
    form = AppForm()
    error_type = form.check_errors()

    if error_type:
        form.get_error_window(error_type)
        form.error_window.show()
    else:
        form.configure()

    # Run the main Qt loop
    sys.exit(app.exec())
