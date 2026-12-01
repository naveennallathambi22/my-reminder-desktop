# Build and Packaging Guide — My Reminder

This document specifies the exact instructions for configuring, building, testing, and packaging **My Reminder** on Windows 11.

---

## 1. System Requirements

- **Operating System:** Windows 11 (64-bit, Build 22000+)
- **Shell:** Windows PowerShell 5.1+ or PowerShell 7+
- **Python Version:** Python 3.10 to 3.12 (64-bit)
- **Tools:**
  - `winget` (Windows Package Manager, pre-installed on Windows 11)
  - Inno Setup 6 (optional, for generating `.exe` setup installers)

---

## 2. Environment Setup

### 2.1 Virtual Environment Creation
From PowerShell at the project root:

```powershell
# Set execution policy for current PowerShell session if restricted
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned

# Create isolated Python virtual environment
python -m venv .venv

# Activate the virtual environment
.\.venv\Scripts\Activate.ps1
```

### 2.2 Installing Dependencies
Upgrade pip and install the production and testing dependencies:

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## 3. Running and Testing

### 3.1 Run Smoke Tests
Verify environment integrity, configuration defaults, and package imports:

```powershell
pytest -v
```

### 3.2 Launch Application in Development Mode
```powershell
python -m app.main
```

### 3.3 Optional Streamlit Prototype
If using the web-based preview dashboard:
```powershell
pip install streamlit
streamlit run streamlit_app/app.py
```

---

## 4. Packaging with PyInstaller

To bundle My Reminder into a standalone native Windows executable without requiring users to install Python:

```powershell
# Using the production spec file:
.\.venv\Scripts\python -m PyInstaller MyReminder.spec --clean
```

### Output:
- The compiled standalone binary is placed in: `dist/MyReminder.exe`
- Temporary build files in `build/` and `.spec` outputs are automatically excluded by `.gitignore`.

---

## 5. Installer Creation (Inno Setup)

To build a professional Windows 10/11 installer wizard with start menu shortcuts, uninstaller, and auto-start support:

1. Download and install Inno Setup 6 (free from [jrsoftware.org](https://jrsoftware.org/isdl.php) or via `winget install JRSoftware.InnoSetup`).
2. Run the Inno Setup compiler:
```powershell
# Using Inno Setup 6 compiler:
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer\setup.iss
# Or if installed system-wide:
# & "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\setup.iss
```
3. The generated installer is output to: `installer/Output/MyReminder_Setup_v0.1.0.exe`.

---

## 6. Build Artifact Hygiene

All compiled assets (`build/`, `dist/`, `*.spec`, `installer/Output/`) and user SQLite databases (`*.db`, `*.sqlite`, `data/*.db`) are strictly excluded from source control via `.gitignore`.
