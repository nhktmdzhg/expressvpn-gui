import os
import re
import subprocess
import http.client as httplib
from threading import Event, Timer

import pexpect


class RepeatingTimer(Timer):
    def __init__(self, interval, function, *args, **kwargs):
        super(RepeatingTimer, self).__init__(interval, function, *args, **kwargs)
        self.args = args
        self.kwargs = kwargs
        self.function = function
        self.interval = interval
        self.finished = Event()

    def run(self):
        while not self.finished.is_set():
            self.finished.wait(self.interval)
            self.function(*self.args, **self.kwargs)

        self.finished.set()


def _escape_ansi(line):
    ansi_escape = re.compile(r"(?:\x1B[@-_]|[\x80-\x9F])[0-?]*[ -/]*[@-~]")

    return ansi_escape.sub("", line)


def _remove_whitespace(string, num=2):
    return re.split(r"\s{" + str(num) + ",}", string)


def _parse_all_locations():
    output = subprocess.check_output("expressvpn list all", shell=True)
    result = output.decode().split("\n")
    results = [_remove_whitespace(el) for el in result]
    output = []
    start_key = 0

    for key, element in enumerate(results):
        new_el = []
        element = list(filter(None, element))

        if len(element) > 0:
            element[0] = element[0].split()[0]

        for el in element:
            el_break = el.split(") ", 1)[-1]
            new_el.append(el_break)

        if new_el:
            output.append(new_el)
            # Check if this is the smart location line after adding to output
            if new_el[0] == "smart":
                start_key = len(output) - 1  # Index of the element we just added

    _len = len(output)-1
    # Include smart location in the output
    return output[start_key:] if start_key == _len else output[start_key:]


def _get_locations_dict():
    output = _parse_all_locations()
    locations = {}

    for element in output:
        location = (
            element[-1].strip() if element[-1].strip() != "Y" else element[-2].strip()
        )
        key = element[0].strip()
        locations[location] = key

    return locations


def get_settings(settings_file):
    if not os.path.exists(settings_file):
        open(settings_file, "w").close()
        return None

    with open(settings_file, "r") as f:
        lines = f.readlines()

    if len(lines) < 1 or lines[0] not in _get_locations_dict():
        return None

    return lines[0]


def set_settings(settings_file, location):
    with open(settings_file, "w") as f:
        f.write(location)


def get_locations_list():
    output = _parse_all_locations()
    locations = []
    smart_location = None

    for element in output:
        location = (
            element[-1].strip() if element[-1].strip() != "Y" else element[-2].strip()
        )
        # Check if this is the smart location by checking the first element (alias)
        if element[0].strip() == "smart":
            smart_location = "Smart Location"  # Use a friendly name
        else:
            locations.append(location)

    # Sort all locations except smart location
    locations.sort()

    # Add smart location at the beginning if found
    if smart_location:
        locations.insert(0, smart_location)

    return locations


def get_protocol_list():
    output = subprocess.check_output("expressvpn protocol --list", shell=True)
    result = output.decode().split("\n")

    return [protocol for protocol in result if protocol]


def get_preferences_dict():
    output = subprocess.check_output("expressvpn preferences", shell=True)
    result = output.decode().split("\n")
    preferences = {}

    for element in result:
        if not element:
            continue
        preference = _remove_whitespace(element, 1)
        preferences[preference[0]] = preference[1]

    return preferences


def set_network_lock(lock_type="default"):
    subprocess.Popen(
        [f"expressvpn preferences set network_lock {lock_type}"], shell=True
    )


def set_protocol(protocol_type="default"):
    subprocess.Popen([f"expressvpn protocol {protocol_type}"], shell=True)


def set_preference(key, value):
    """Set a preference using expressvpn preferences set command"""
    subprocess.Popen([f"expressvpn preferences set {key} {value}"], shell=True)


def set_auto_connect(enabled=False):
    """Set auto_connect preference"""
    value = "true" if enabled else "false"
    set_preference("auto_connect", value)


def set_block_ads(enabled=False):
    """Set block_ads preference"""
    value = "true" if enabled else "false"
    set_preference("block_ads", value)


def set_block_adult(enabled=False):
    """Set block_adult preference"""
    value = "true" if enabled else "false"
    set_preference("block_adult", value)


def set_block_all(enabled=False):
    """Set block_all preference"""
    value = "true" if enabled else "false"
    set_preference("block_all", value)


def set_block_malicious(enabled=True):
    """Set block_malicious preference"""
    value = "true" if enabled else "false"
    set_preference("block_malicious", value)


def set_block_trackers(enabled=True):
    """Set block_trackers preference"""
    value = "true" if enabled else "false"
    set_preference("block_trackers", value)


def set_desktop_notifications(enabled=True):
    """Set desktop_notifications preference"""
    value = "true" if enabled else "false"
    set_preference("desktop_notifications", value)


def set_disable_ipv6(enabled=True):
    """Set disable_ipv6 preference"""
    value = "true" if enabled else "false"
    set_preference("disable_ipv6", value)


def set_lightway_cipher(cipher="auto"):
    """Set lightway_cipher preference"""
    set_preference("lightway_cipher", cipher)


def set_send_diagnostics(enabled=False):
    """Set send_diagnostics preference"""
    value = "true" if enabled else "false"
    set_preference("send_diagnostics", value)


def start_expressvpn_service():
    """Start ExpressVPN service using pkexec for privilege escalation"""
    try:
        # Try to start the service using pkexec
        result = subprocess.run([
            "pkexec", "systemctl", "start", "expressvpn"
        ], capture_output=True, text=True, timeout=30)

        if result.returncode == 0:
            print("ExpressVPN service started successfully")
            return True
        else:
            print(f"Failed to start ExpressVPN service: {result.stderr}")
            return False

    except subprocess.TimeoutExpired:
        print("Timeout while starting ExpressVPN service")
        return False
    except Exception as e:
        print(f"Error starting ExpressVPN service: {e}")
        return False


def check_and_start_daemon():
    """Check if daemon is running, if not try to start it"""
    if check_daemon():
        return True

    print("ExpressVPN daemon is not running. Attempting to start...")

    # Try to start the service
    if start_expressvpn_service():
        # Wait a moment for the service to start
        import time
        time.sleep(2)

        # Check again if daemon is now running
        if check_daemon():
            print("ExpressVPN daemon started successfully")
            return True
        else:
            print("ExpressVPN daemon failed to start after service start")
            return False
    else:
        print("Failed to start ExpressVPN service")
        return False


def get_location_key(location):
    # Handle Smart Location specially
    if location == "Smart Location":
        return "smart"

    data = _get_locations_dict()
    key = data.get(location, "smart")

    return key


def get_active_location():
    output = subprocess.check_output("expressvpn status", shell=True)
    result = _escape_ansi(output.decode())
    result = result.split("\n")
    location = None

    for res in result:
        if not res.startswith("Connected to "):
            continue
        location = res.replace("Connected to ", "")

    return location


def check_expressvpn():
    output = subprocess.check_output("expressvpn -v", shell=True)
    result = _escape_ansi(output.decode())

    if "expressvpn version" in result:
        return True

    return False


def check_daemon():
    try:
        _ = subprocess.check_output("expressvpn status", shell=True)
    except subprocess.CalledProcessError:
        return False

    return True


def check_connection():
    conn = httplib.HTTPSConnection("google.com", timeout=5)
    try:
        conn.request("GET", "/")
        return True
    except Exception:
        return False
    finally:
        conn.close()


def activate_command(key):
    child = pexpect.spawn("expressvpn activate")
    child.expect("Enter activation code: ")
    child.sendline(key)
    child.read()


def connect_command(key):
    subprocess.Popen([f"expressvpn connect {key}"], shell=True)


def disconnect_command():
    subprocess.Popen(["expressvpn disconnect"], shell=True)


def is_activated():
    if not check_daemon():
        return False

    output = subprocess.check_output("expressvpn status", shell=True)
    result = _escape_ansi(output.decode())

    if "Not Activated" in result:
        return False

    return True


def is_connected():
    if not check_daemon():
        return False

    output = subprocess.check_output("expressvpn status", shell=True)
    result = _escape_ansi(output.decode())

    if "Connected to" in result:
        return True

    return False
