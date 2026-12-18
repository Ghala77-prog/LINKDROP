
<div align="center">

# LINKDROP

### Share files. Scan a QR. Stay connected.

A lightweight file-sharing experience built to make transferring files between devices simple.

**Web Application · Windows Desktop App · QR-Based Transfers**

[**Try the Web App**](https://linkdrop-uzab.onrender.com) · [**Download for Windows**](https://github.com/Ghala77-prog/LINKDROP/releases/tag/v1.0.0)

</div>

---

## About

**LINKDROP** is a file-transfer application that connects devices through a simple, QR-based workflow.

Instead of dealing with complicated setup processes, users can select a file, generate a QR code, and continue the transfer from another device.

LINKDROP is available in two versions:

- **Web:** Browser-based file sharing with temporary transfer sessions.
- **Windows:** A desktop application designed for local Wi-Fi file transfers.

## Features

- QR-code-based file sharing
- Simple, responsive interface
- No account required
- File transfer between desktop and mobile devices
- Sender approval workflow
- Temporary transfer sessions
- Windows desktop application
- Browser-based web version


## Preview

### Windows Desktop Application

![Windows QR Transfer](desktop/screenshots/qr-transfer.png)

![Windows Send](desktop/screenshots/send.png)

![Windows Receive](desktop/screenshots/receive.png)

### Web Application

![Web QR Transfer](web/screenshots/qr-transfer.png)

![Web Send](web/screenshots/send.png)

![Web Receive](web/screenshots/receive.png)


## Get Started

### Web Application

Open the live application:

**https://linkdrop-uzab.onrender.com**

Select a file, generate a QR code, and follow the instructions on the receiving device.

*The free hosting service may take a short time to start after inactivity.*

### Windows Application

1. Visit the [latest published Windows release](https://github.com/Ghala77-prog/LINKDROP/releases/tag/v1.0.0).
2. Download `LINKDROP.exe`.
3. Launch the application on Windows.
4. Connect the participating devices to the same Wi-Fi network.
5. Select a file and generate a QR code to begin sharing.

**Note:** Windows may display a SmartScreen warning because the executable is not code-signed.

## Technology

**Backend:** Python, FastAPI, Uvicorn

**Desktop:** pywebview, PyInstaller

**Frontend:** HTML, CSS, JavaScript

**QR Generation:** Python qrcode

**Deployment:** Render, GitHub Releases

## Security & Limitations

LINKDROP is intended for convenient, temporary file sharing.

The web version includes temporary sessions and an approval workflow. The Windows version is designed for use on trusted local Wi-Fi networks.

The Windows local transfer connection uses unencrypted HTTP. Avoid transferring sensitive files over untrusted networks.

The application is not a substitute for an encrypted, security-audited file-transfer service.

## Project Structure

```text
LINKDROP/
├── desktop/      # Windows desktop application
├── web/          # Web application
├── .gitignore
└── README.md
```

## Creator

**Ghala Alharbi**

*Engineered by Ghala Alharbi*

© 2026 Ghala Alharbi. All rights reserved.

