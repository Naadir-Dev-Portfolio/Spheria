# extensions/spheria_functions/other_functions.py

import subprocess
import os
import platform
from pathlib import Path
import webbrowser
import datetime
from PIL import ImageGrab  # Install via `pip install Pillow`
from ctypes import POINTER, cast
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume  # Install via `pip install pycaw comtypes` (Windows only)


# Mapping of program names to their executable paths
PROGRAM_PATHS = {
    "Adobe": r"C:\Program Files\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe",
    "ApowerREC": r"C:\Program Files (x86)\ApowerREC\ApowerREC.exe",
    "Bethesda": r"C:\Program Files (x86)\Bethesda\BethesdaLauncher.exe",
    "Binance": r"C:\Program Files\Binance\Binance.exe",
    "Blender": r"C:\Program Files\Blender Foundation\Blender\blender.exe",
    "Brave": r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    "CCleaner": r"C:\Program Files\CCleaner\CCleaner.exe",
    "CrystalDiskInfo": r"C:\Program Files\CrystalDiskInfo\DiskInfo.exe",
    "Cursor": r"C:\Program Files\Cursor\Cursor.exe",
    "Dropbox": r"C:\Program Files\Dropbox\Client\Dropbox.exe",
    "EaseUS": r"C:\Program Files\EaseUS\EaseUS.exe",
    "Enscape": r"C:\Program Files\Enscape\Enscape.exe",
    "Epic Games": r"C:\Program Files\Epic Games\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe",
    "FabFilter": r"C:\Program Files\FabFilter\FabFilter.exe",
    "GIMP": r"C:\Program Files\GIMP 2\bin\gimp-2.10.exe",
    "Google Chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "Google Earth": r"C:\Program Files\Google\Google Earth Pro\client\googleearth.exe",
    "HandBrake": r"C:\Program Files\HandBrake\HandBrake.exe",
    "HitPaw": r"C:\Program Files\HitPaw\HitPaw.exe",
    "Excel": r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE",
    "Word": r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE",
    "Access": r"C:\Program Files\Microsoft Office\root\Office16\MSACCESS.EXE",
    "PowerPoint": r"C:\Program Files\Microsoft Office\root\Office16\POWERPNT.EXE",
    "OneNote": r"C:\Program Files\Microsoft Office\root\Office16\ONENOTE.EXE",
    "Teams": r"C:\Users\%USERNAME%\AppData\Local\Microsoft\Teams\Update.exe",
    "Microsoft Edge": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "Microsoft OneDrive": r"C:\Program Files\Microsoft OneDrive\OneDrive.exe",
    "Microsoft Visual Studio": r"C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\devenv.exe",
    "Mozilla Firefox": r"C:\Program Files\Mozilla Firefox\firefox.exe",
    "Notepad++": r"C:\Program Files\Notepad++\notepad++.exe",
    "NoxPlayer": r"C:\Program Files\Nox\bin\Nox.exe",
    "OBS Studio": r"C:\Program Files\obs-studio\bin\64bit\obs64.exe",
    "Octoparse": r"C:\Program Files\Octoparse\Octoparse.exe",
    "Oculus": r"C:\Program Files\Oculus\Support\oculus-client\OculusClient.exe",
    "OnScreen Control": r"C:\Program Files\Dell\Dell Display Manager\DellDisplayManager.exe",
    "Origin": r"C:\Program Files\Origin\Origin.exe",
    "PCMark": r"C:\Program Files\UL\PCMark\PCMark10.exe",
    "Power Automate": r"C:\Program Files (x86)\Microsoft Power Automate\PowerAutomate.exe",
    "PowerISO": r"C:\Program Files\PowerISO\poweriso.exe",
    "PureVPN": r"C:\Program Files\PureVPN\PureVPN.exe",
    "Revo Uninstaller": r"C:\Program Files\Revo Uninstaller\RevoUnin.exe",
    "Rosetta Stone": r"C:\Program Files\Rosetta Stone\RosettaStone.exe",
    "SketchUp": r"C:\Program Files\SketchUp\SketchUp 2021\SketchUp.exe",
    "Speccy": r"C:\Program Files\Speccy\Speccy.exe",
    "Splashtop": r"C:\Program Files\Splashtop\Splashtop Streamer\SplashtopStreamer.exe",
    "Steam": r"C:\Program Files (x86)\Steam\Steam.exe",
    "Synthesia": r"C:\Program Files\Synthesia\Synthesia.exe",
    "VLC media player": r"C:\Program Files\VideoLAN\VLC\vlc.exe",
    "VNC Viewer": r"C:\Program Files\RealVNC\VNC Viewer\vncviewer.exe",
    "Visual Studio Code": r"C:\Program Files\Microsoft VS Code\Code.exe",
    "MakeHuman-Community": r"C:\Program Files\MakeHuman\makehuman.exe",
    "Outlook": r"C:\Program Files\Microsoft Office\root\Office16\OUTLOOK.EXE",
    "Qt Designer": r"C:\Qt\Qt5.15.2\5.15.2\mingw81_64\bin\designer.exe",
    "Qt Creator": r"C:\Qt\Qt5.15.2\5.15.2\mingw81_64\bin\qtcreator.exe",
    "Ableton Live": r"C:\Program Files\Ableton\Live 11 Suite\Program\Ableton Live 11 Suite.exe",
    "Live": r"C:\Program Files\Ableton\Live 11 Suite\Program\Ableton Live 11 Suite.exe",
    "File Explorer": r"C:\Windows\explorer.exe",
    "Telegram": r"C:\Users\%USERNAME%\AppData\Roaming\Telegram Desktop\Telegram.exe",
    "Spotify": r"C:\Users\%USERNAME%\AppData\Roaming\Spotify\Spotify.exe",
    "Disney Plus": r"C:\Program Files\DisneyPlus\DisneyPlus.exe",
    "Films and TV": r"C:\Program Files\WindowsApps\Microsoft.ZuneVideo_10.22051.12301.0_x64__8wekyb3d8bbwe\Video.UI.exe",
    "Maps": r"C:\Program Files\WindowsApps\Microsoft.WindowsMaps_10.22051.14905.0_x64__8wekyb3d8bbwe\maps.exe",
    "Paint": r"C:\Windows\System32\mspaint.exe",
    "Skype": r"C:\Program Files (x86)\Microsoft\Skype for Desktop\Skype.exe",
    "Zoom": r"C:\Users\%USERNAME%\AppData\Roaming\Zoom\bin\Zoom.exe",
    "Slack": r"C:\Users\%USERNAME%\AppData\Local\slack\slack.exe",
    "Microsoft To Do": r"C:\Program Files\WindowsApps\Microsoft.ToDo_4.47.15231.0_x64__8wekyb3d8bbwe\ToDo.exe"
}

# Mapping of program names to their process names for closing
PROCESS_NAMES = {
    "Adobe": "AcroRd32.exe",
    "Chrome": "chrome.exe",
    "Firefox": "firefox.exe",
    "Excel": "EXCEL.EXE",
    "Word": "WINWORD.EXE",
    "PowerPoint": "POWERPNT.EXE",
    "OneNote": "ONENOTE.EXE",
    "Outlook": "OUTLOOK.EXE",
    "Visual Studio Code": "Code.exe",
    "Notepad++": "notepad++.exe",
    "Brave": "brave.exe",
    "Spotify": "Spotify.exe",
    "Zoom": "Zoom.exe",
    "Slack": "slack.exe",
    "Teams": "Teams.exe",
    "Skype": "Skype.exe",
    # ... add other mappings as necessary
}


def open_program(program_name):
    """
    Opens the specified program based on the operating system.

    Args:
        program_name (str): The name of the program to open.

    Returns:
        str: Success or error message.
    """
    try:
        # Since it's Windows-only, we can omit other OS checks
        program_path = PROGRAM_PATHS.get(program_name)
        if not program_path:
            return f"Program '{program_name}' is not supported or path is not defined."

        # Replace environment variables like %USERNAME%
        program_path = os.path.expandvars(program_path)
        if not Path(program_path).exists():
            return f"Executable for '{program_name}' not found at {program_path}."

        subprocess.Popen([program_path])
        return f"{program_name} has been opened successfully."

    except Exception as e:
        return f"Failed to open {program_name}: {e}"


# Define individual open functions
def open_adobe():
    return open_program("Adobe")


def open_apowerrec():
    return open_program("ApowerREC")


def open_bethesda():
    return open_program("Bethesda")


def open_binance():
    return open_program("Binance")


def open_blender():
    return open_program("Blender")


def open_brave():
    return open_program("Brave")


def open_ccleaner():
    return open_program("CCleaner")


def open_crystaldiskinfo():
    return open_program("CrystalDiskInfo")


def open_cursor():
    return open_program("Cursor")


def open_dropbox():
    return open_program("Dropbox")


def open_easeus():
    return open_program("EaseUS")


def open_enscape():
    return open_program("Enscape")


def open_epic_games():
    return open_program("Epic Games")


def open_fabfilter():
    return open_program("FabFilter")


def open_gimp():
    return open_program("GIMP")


def open_google_chrome():
    return open_program("Google Chrome")


def open_google_earth():
    return open_program("Google Earth")


def open_handbrake():
    return open_program("HandBrake")


def open_hitpaw():
    return open_program("HitPaw")


def open_excel():
    return open_program("Excel")


def open_word():
    return open_program("Word")


def open_access():
    return open_program("Access")


def open_powerpoint():
    return open_program("PowerPoint")


def open_onenote():
    return open_program("OneNote")


def open_teams():
    return open_program("Teams")


def open_microsoft_edge():
    return open_program("Microsoft Edge")


def open_microsoft_onedrive():
    return open_program("Microsoft OneDrive")


def open_microsoft_visual_studio():
    return open_program("Microsoft Visual Studio")


def open_mozilla_firefox():
    return open_program("Mozilla Firefox")


def open_notepad_plus_plus():
    return open_program("Notepad++")


def open_noxplayer():
    return open_program("NoxPlayer")


def open_obs_studio():
    return open_program("OBS Studio")


def open_octoparse():
    return open_program("Octoparse")


def open_oculus():
    return open_program("Oculus")


def open_onscreen_control():
    return open_program("OnScreen Control")


def open_origin():
    return open_program("Origin")


def open_pcmark():
    return open_program("PCMark")


def open_power_automate():
    return open_program("Power Automate")


def open_poweriso():
    return open_program("PowerISO")


def open_purevpn():
    return open_program("PureVPN")


def open_revo_uninstaller():
    return open_program("Revo Uninstaller")


def open_rosetta_stone():
    return open_program("Rosetta Stone")


def open_sketchup():
    return open_program("SketchUp")


def open_speccy():
    return open_program("Speccy")


def open_splashtop():
    return open_program("Splashtop")


def open_steam():
    return open_program("Steam")


def open_synthesia():
    return open_program("Synthesia")


def open_vlc_media_player():
    return open_program("VLC media player")


def open_vnc_viewer():
    return open_program("VNC Viewer")


def open_visual_studio_code():
    return open_program("Visual Studio Code")


def open_makehuman_community():
    return open_program("MakeHuman-Community")


def open_outlook():
    return open_program("Outlook")


def open_qt_designer():
    return open_program("Qt Designer")


def open_qt_creator():
    return open_program("Qt Creator")


def open_ableton_live():
    return open_program("Ableton Live")


def open_live():
    return open_program("Live")


def open_file_explorer():
    return open_program("File Explorer")


def open_telegram():
    return open_program("Telegram")


def open_spotify():
    return open_program("Spotify")


def open_disney_plus():
    return open_program("Disney Plus")


def open_films_and_tv():
    return open_program("Films and TV")


def open_maps():
    return open_program("Maps")


def open_paint():
    return open_program("Paint")


def open_skype():
    return open_program("Skype")


def open_zoom():
    return open_program("Zoom")


def open_slack():
    return open_program("Slack")


def open_microsoft_to_do():
    return open_program("Microsoft To Do")


def close_program(program_name):
    """
    Closes the specified program based on the operating system.

    Args:
        program_name (str): The name of the program to close.

    Returns:
        str: Success or error message.
    """
    try:
        # Since it's Windows-only, we can omit other OS checks
        process_name = PROCESS_NAMES.get(program_name)
        if not process_name:
            return f"Process name for '{program_name}' is not defined."

        subprocess.run(['taskkill', '/F', '/IM', process_name], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return f"{program_name} has been closed successfully."

    except Exception as e:
        return f"Failed to close {program_name}: {e}"


def take_screenshot(save_path=None):
    """
    Takes a screenshot of the entire screen.

    Args:
        save_path (str, optional): Path to save the screenshot. If None, saves to the current directory with a timestamp.

    Returns:
        str: Success or error message.
    """
    try:
        if not save_path:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            save_path = f"screenshot_{timestamp}.png"
        screenshot = ImageGrab.grab()
        screenshot.save(save_path)
        return f"Screenshot saved at {save_path}."
    except Exception as e:
        return f"Failed to take screenshot: {e}"


def open_url(url):
    """
    Opens the specified URL in the default web browser.

    Args:
        url (str): The URL to open.

    Returns:
        str: Success or error message.
    """
    try:
        webbrowser.open(url)
        return f"URL '{url}' has been opened in your default browser."
    except Exception as e:
        return f"Failed to open URL '{url}': {e}"


def set_volume(level):
    """
    Sets the system volume to the specified level (0-100).

    Args:
        level (int): Volume level to set (0-100).

    Returns:
        str: Success or error message.
    """
    try:
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))
        volume.SetMasterVolumeLevelScalar(level / 100, None)
        return f"System volume set to {level}%."
    except Exception as e:
        return f"Failed to set volume: {e}"


def increase_volume(amount=10):
    """
    Increases the system volume by the specified amount.

    Args:
        amount (int, optional): Amount to increase volume by (default is 10).

    Returns:
        str: Success or error message.
    """
    try:
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))
        current_volume = volume.GetMasterVolumeLevelScalar()
        new_volume = min(current_volume + (amount / 100), 1.0)
        volume.SetMasterVolumeLevelScalar(new_volume, None)
        return f"System volume increased by {amount}%."
    except Exception as e:
        return f"Failed to increase volume: {e}"


def decrease_volume(amount=10):
    """
    Decreases the system volume by the specified amount.

    Args:
        amount (int, optional): Amount to decrease volume by (default is 10).

    Returns:
        str: Success or error message.
    """
    try:
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))
        current_volume = volume.GetMasterVolumeLevelScalar()
        new_volume = max(current_volume - (amount / 100), 0.0)
        volume.SetMasterVolumeLevelScalar(new_volume, None)
        return f"System volume decreased by {amount}%."
    except Exception as e:
        return f"Failed to decrease volume: {e}"


def execute_system_command(command):
    """
    Executes the specified system command.

    Args:
        command (str): The command to execute.

    Returns:
        str: Output of the command or error message.
    """
    try:
        result = subprocess.check_output(command, shell=True, stderr=subprocess.STDOUT, universal_newlines=True)
        return f"Command executed successfully:\n{result}"
    except subprocess.CalledProcessError as e:
        return f"Command failed with error:\n{e.output}"
    except Exception as e:
        return f"Failed to execute command: {e}"


def create_file(file_path, content=""):
    """
    Creates a new file at the specified path with optional content.

    Args:
        file_path (str): The path where the file will be created.
        content (str, optional): Content to write into the file.

    Returns:
        str: Success or error message.
    """
    try:
        with open(file_path, 'w') as f:
            f.write(content)
        return f"File created at {file_path}."
    except Exception as e:
        return f"Failed to create file at {file_path}: {e}"


def create_folder(folder_path):
    """
    Creates a new folder at the specified path.

    Args:
        folder_path (str): The path where the folder will be created.

    Returns:
        str: Success or error message.
    """
    try:
        os.makedirs(folder_path, exist_ok=True)
        return f"Folder created at {folder_path}."
    except Exception as e:
        return f"Failed to create folder at {folder_path}: {e}"


def restart_system():
    """
    Restarts the system.

    Returns:
        str: Success or error message.
    """
    try:
        subprocess.Popen(['shutdown', '/r', '/t', '0'])
        return "System is restarting..."
    except Exception as e:
        return f"Failed to restart system: {e}"


def shutdown_system():
    """
    Shuts down the system.

    Args:
        None

    Returns:
        str: Success or error message.
    """
    try:
        subprocess.Popen(['shutdown', '/s', '/t', '0'])
        return "System is shutting down..."
    except Exception as e:
        return f"Failed to shut down system: {e}"


def open_program_with_args(program_name, args):
    """
    Opens the specified program with additional arguments.

    Args:
        program_name (str): The name of the program to open.
        args (list): A list of arguments to pass to the program.

    Returns:
        str: Success or error message.
    """
    try:
        program_path = PROGRAM_PATHS.get(program_name)
        if not program_path:
            return f"Program '{program_name}' is not supported or path is not defined."

        # Replace environment variables like %USERNAME%
        program_path = os.path.expandvars(program_path)
        if not Path(program_path).exists():
            return f"Executable for '{program_name}' not found at {program_path}."

        subprocess.Popen([program_path] + args)
        return f"{program_name} has been opened with arguments {args} successfully."

    except Exception as e:
        return f"Failed to open {program_name} with arguments {args}: {e}"


def open_chrome_with_incognito():
    """
    Opens Google Chrome in incognito mode.

    Returns:
        str: Success or error message.
    """
    return open_program_with_args("Google Chrome", ["--incognito"])




def summarize_headlines(
    headlines_csv_path=r"C:\Users\Studio\Documents\Echo Sphere One\Main\gui\extensions\webScrapes\headlines.csv",
    api_key_path=r"C:\Users\Studio\Documents\Echo Sphere One\Main\gui\extensions\keys\google_genai_api.txt",
    model_name="gemini-2.5-flash-lite",
) -> str:
    import csv
    import os
    import google.generativeai as genai

    def _read_api_key(p):
        with open(p, "r", encoding="utf-8") as f:
            return f.readline().strip()

    key = _read_api_key(api_key_path)
    if not key:
        raise ValueError("EMPTY_API_KEY")

    genai.configure(api_key=key)

    if not os.path.exists(headlines_csv_path):
        raise FileNotFoundError(headlines_csv_path)

    lines = []
    with open(headlines_csv_path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        rows = list(reader)

    if len(rows) < 2:
        return "NO_HEADLINES_FOUND"

    headers = rows[0]
    data_rows = rows[1:]

    for row in data_rows:
        joined = " | ".join(cell.strip() for cell in row if cell.strip())
        if joined:
            lines.append(joined)

    if not lines:
        return "NO_HEADLINES_FOUND"

    prompt = (
        "You are a high-signal filter.\n"
        "Read ALL headlines below.\n"
        "Select ONLY what matters most to this user.\n"
        "Return EXACTLY 2 sentences.\n"
        "Priorities: UK unemployment first, then US, then global; interest rates, inflation, central banks; Big Tech and AI.\n"
        "Do NOT invent anything. Only reference what appears verbatim.\n\n"
        + "\n".join(lines)
    )

    model = genai.GenerativeModel(model_name)
    res = model.generate_content(prompt)
    return (res.text or "").strip()


def summarize_trends(
    trends_csv_path=r"C:\Users\Studio\Documents\Echo Sphere One\Main\gui\extensions\webScrapes\trends.csv",
    api_key_path=r"C:\Users\Studio\Documents\Echo Sphere One\Main\gui\extensions\keys\google_genai_api.txt",
    model_name="gemini-2.5-flash-lite",
) -> str:
    import csv
    import os
    import google.generativeai as genai

    def _read_api_key(p):
        with open(p, "r", encoding="utf-8") as f:
            return f.readline().strip()

    key = _read_api_key(api_key_path)
    if not key:
        raise ValueError("EMPTY_API_KEY")

    genai.configure(api_key=key)

    if not os.path.exists(trends_csv_path):
        raise FileNotFoundError(trends_csv_path)

    lines = []
    with open(trends_csv_path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        rows = list(reader)

    if len(rows) < 2:
        return "NO_TRENDS_FOUND"

    for row in rows[1:]:
        joined = " | ".join(cell.strip() for cell in row if cell.strip())
        if joined:
            lines.append(joined)

    if not lines:
        return "NO_TRENDS_FOUND"

    prompt = (
        "You are a high-signal trend interpreter.\n"
        "Read ALL trends below.\n"
        "Select ONLY what matters to this user.\n"
        "Return EXACTLY 2 sentences.\n"
        "Focus on macro economy, rates, jobs, AI, Big Tech.\n"
        "You will be given a list of words that are trending globally.\n"
        "If any notable figure is mentioned, mention it.\n"
        "Mention the countries it will be trending, all countries are relevant.\n"
        "Do NOT invent anything. Only reference what appears verbatim.\n\n"
        + "\n".join(lines)
    )

    model = genai.GenerativeModel(model_name)
    res = model.generate_content(prompt)
    return (res.text or "").strip()


if __name__ == "__main__":
    print(summarize_headlines_csv_with_gemini())
    print()
    print(summarize_trends_csv_with_gemini())