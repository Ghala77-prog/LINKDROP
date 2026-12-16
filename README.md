
<div align="center">

# LINKDROP

### Your files. Your network.

A local file-sharing desktop application built with Python & FastAPI.

**Software Engineering · Local Networking · Desktop Development**

</div>

---

## Overview

LINKDROP is a Windows desktop application that enables file sharing between computers and mobile devices over a local Wi-Fi network.

No cloud storage. No accounts. Just scan and transfer.

## Application Preview

### 01 — Send Files

Select a file and generate a temporary sharing link.

![LINKDROP Send Interface](screenshots/send.png)

### 02 — Receive Files

Receive files from mobile devices with approval controls.

![LINKDROP Receive Interface](screenshots/receive.png)

### 03 — QR-Based Transfer

Scan a QR code to connect and transfer files.

![LINKDROP QR Transfer](screenshots/qr-transfer.png)

---

## Engineering & Architecture

LINKDROP combines backend engineering, desktop development, and local networking into a standalone Windows application.

### System Architecture

```text
Windows Desktop (PyWebView)
            |
            v
     FastAPI Backend
            |
     Session Management
       /          \
   Upload       Download
       \          /
        Local Wi-Fi
            |
            v
     Mobile Browser
```

### Core Implementation

- **Backend:** FastAPI handles local HTTP communication and file transfers.
- **Session Management:** Randomly generated tokens with 10-minute expiration.
- **Transfer Control:** Approve or reject incoming files and stop active sessions.
- **Desktop Integration:** PyWebView embeds the interface in a Windows application.
- **File Handling:** Native Windows dialog for choosing where to save files.
- **Deployment:** PyInstaller packages the application into a standalone executable.

## Technology Stack

| Component | Technology |
|---|---|
| Language | Python |
| Backend | FastAPI |
| Frontend | HTML, CSS, JavaScript |
| Desktop | PyWebView |
| Networking | Local HTTP |
| Packaging | PyInstaller |

## Getting Started

1. Download LINKDROP from [Releases](../../releases) once the executable is published.
2. Launch the application on Windows.
3. Connect both devices to the same trusted Wi-Fi network.
4. Choose **Send** or **Receive**.
5. Scan the QR code and transfer your file.

## Privacy & Security

LINKDROP follows a local-first approach without requiring cloud storage or user accounts.

- Temporary access tokens.
- Automatic session expiration after 10 minutes.
- User approval for incoming transfers.
- Manual session control.

**Security Note:** Transfers currently use unencrypted HTTP. LINKDROP is intended for trusted private Wi-Fi networks only.

---

**Version:** 1.0.0 Beta  
**Platform:** Windows 10/11

<div align="center">

**Designed & Developed by Ghala Alharbi**

</div>
