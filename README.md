# OptiLearn

> **Offline-First, Multilingual, Adaptive LMS for the millions of refugee and struggling students in Sri Lanka and around the world.**

A teacher in a crowded rural school in Sri Lanka, or in a refugee camp, opens a laptop. Every phone and tablet in the room connects to an AI tutor that speaks each student's own language, turns a file in any language into an explanation, and quizzes every student at their level. When the teacher talks, students read a live translation on their own screen supporting 100+ languages. No internet. No cloud account. No subscription. No IT department.

That's OptiLearn.

Opti5 Labs

[Website](https://opti-learn.com/) · [Technical Architecture](https://miro.com/app/board/uXjVHSbGyBQ=/?focusWidget=3458764672167765361&embedMode=view_only_without_ui&embedId=351779570391) · [Launch Video](https://youtu.be/xBmYVeZDUVs) · [Demo Video](https://youtu.be/9Bj8oELbPkk?si=L6l9JOQh8E9GYfeL) 

![OptiLearn](opti-learn-thumbanil.png)

---

## Contents

- [The Problem](#the-problem)
- [What OptiLearn Does](#what-optilearn-does)
- [Why Gemma 4](#why-gemma-4)
- [Key Features](#key-features)
  - [For Students](#for-students)
  - [For Teachers](#for-teachers)
- [How It Works](#how-it-works)
- [Architecture](#architecture)
- [Getting Started](#getting-started)
  - [Option 1: Windows App (for teachers)](#option-1-windows-app-for-teachers)
  - [Option 2: Run from Source (developers, Linux, macOS)](#option-2-run-from-source-developers-linux-macos)
- [Offline vs Online Mode](#offline-vs-online-mode)
- [Offline Classroom Setup (Step by Step)](#offline-classroom-setup-step-by-step)
- [First-Time Teacher Setup](#first-time-teacher-setup)
- [Environment Variables](#environment-variables)
- [Project Structure](#project-structure)
- [API Reference](#api-reference)
- [Adding Curriculum](#adding-curriculum)
- [Sinhala and Tamil](#sinhala-and-tamil)
- [Building the Windows Installer](#building-the-windows-installer)
- [Model Fine-Tuning](#model-fine-tuning)
- [Troubleshooting](#troubleshooting)
- [Design Principles](#design-principles)
- [Built With](#built-with)
- [License](#license)

---

## The Problem

**100 million children** in conflict zones, refugee camps, and rural communities are out of school or learning in under-resourced classrooms with one teacher per 60+ students and no internet access.

The same gaps exist in many Sri Lankan classrooms, especially in rural and estate schools: large classes, too few teachers, unreliable internet, and students who learn best in Sinhala or Tamil. OptiLearn is built for both settings. Sinhala and Tamil sit at the top of every language list, and everything runs on the teacher's laptop with no internet.

Commercial ed-tech (Khan Academy, Duolingo, Google Classroom) requires cloud connectivity, device accounts, and reliable bandwidth. That excludes the students who need help most.

The hardware exists. Old laptops, Android phones, donated tablets are already in these classrooms. What's missing is software that runs on them.

---

## What OptiLearn Does

One teacher laptop becomes a **local AI tutoring server**. Students connect from any browser over a WiFi hotspot: no app install, no internet.

```
Teacher opens OptiLearn
        │
        ▼
Ollama runs Gemma 4 on the laptop
        │
        ▼
Students connect at http://192.168.137.1:8000 (or scan the QR code)
        │
        ├── Arabic student gets an Arabic tutor at Grade 3 level
        ├── Somali student gets a Somali tutor at Grade 5 level
        ├── French student gets a French tutor at Grade 7 level
        └── Quizzes and mastery update as they answer
```

The AI knows each student by name, tracks what they've mastered, speaks their language, and is prompted to encourage rather than mark answers as "wrong".

---

## Why Gemma 4

- **Runs on an ordinary laptop** with no GPU, using the Gemma 4 E2B model through Ollama
- **Many languages** natively, including Arabic, Somali, Amharic, Tamil, Tigrinya
- **On-device inference** via Ollama: student data stays in the classroom
- **Optional cloud path:** with a Google AI Studio key and an internet connection, translation and notes can use a larger Gemma 4 model in the cloud, and fall back to the laptop when the connection drops
- **Fine-tuning pipeline** included, with a written benchmark of what worked and what didn't (see [Model Fine-Tuning](#model-fine-tuning))

---

## Key Features

### For Students
| Feature | What it does |
|---------|-------------|
| **AI Tutor Chat** | Conversational tutor in the student's language; knows the student's name, grade, and mastery history |
| **Translate & Learn** | Upload a PDF, photo, or text and get a translation plus a grade-level explanation in the student's language |
| **Adaptive Quizzes** | Quizzes generated at the student's level; mastery per topic is the average of their quiz scores |
| **Text-to-Speech** | Offline voices for Sinhala, Tamil, Somali and Bengali, with numbers and fractions read as Sinhala or Tamil words; other languages use the device's built-in browser voice |
| **Sri Lankan School Terms** | Sinhala and Tamil translations use the standard subject terms from the Department of Official Languages glossaries (for example ප්‍රභාසංශ්ලේෂණය and ஒளித்தொகுப்பு for photosynthesis) |
| **Multilingual PDFs** | Download explanations as PDFs rendered correctly for Arabic (RTL), Devanagari, Tamil, Ethiopic and more |
| **AI Voice Avatar** | Beyond Presence voice chat for students who prefer speaking over typing (online, optional, needs a key) |
| **Installable PWA** | Can be added to an Android or iOS home screen; the UI is cached for fast reloads |
| **Trauma-Aware Feedback** | Prompts steer the tutor away from shaming language and towards encouragement |
| **Simple Student Accounts** | Students sign up with a name, username, grade, language and a 4-digit PIN. No email needed |
| **Dyslexia-Friendly Font** | Optional OpenDyslexic font for students with reading difficulties |

### For Teachers
| Feature | What it does |
|---------|-------------|
| **Live Class Mode** | Teacher speaks, Whisper transcribes on the laptop (Sinhala and Tamil lessons use Whisper models trained for those languages), and the AI translates into every student's language |
| **Mastery Heatmap** | Colour-coded grid of every student and every topic at a glance |
| **Automatic Alerts** | Flags students who are inactive, stuck, or declining |
| **Quiz Builder** | Create and assign quizzes; the AI can generate questions from the curriculum |
| **Material Upload** | Upload a PDF or image; it is read (with OCR for images) and indexed so students can ask questions about it |
| **Live Quiz Game** | Join-code quiz game; all student devices play at the same time |
| **PDF Progress Report** | One-click report per student, rendered in their script |
| **Local Network QR Code** | QR code for the hotspot address: students scan to connect, no typing |

---

## How It Works

```
┌─────────────────────────────────────────────────────────┐
│                    Teacher Laptop                       │
│                                                         │
│  ┌────────────┐   ┌──────────────────────────────────┐  │
│  │  Ollama    │◄──│        OptiLearn Server          │  │
│  │ Gemma 4 E2B│   │  FastAPI · uvicorn · :8000/:8443 │  │
│  │  :11434    │   │                                  │  │
│  └────────────┘   │  SQLite · FAISS · Whisper · OCR  │  │
│                   │  React SPA (served as static)    │  │
│                   └──────────────────────────────────┘  │
│                              ▲ :8000 / :8443 (mic)      │
│                   WiFi Hotspot 192.168.137.1            │
└──────────────────────────────┼──────────────────────────┘
                               │
          ┌────────────────────┼────────────────────┐
┌─────────▼──────┐  ┌──────────▼──────┐  ┌──────────▼─────┐
│  Phone/Tablet  │  │  Tablet/Laptop  │  │  Any browser   │
│  (no app)      │  │  (no app)       │  │  (no app)      │
└────────────────┘  └─────────────────┘  └────────────────┘
```

**Online mode** (optional): if the teacher has added a cloud key and the network mode is `auto`, translation and notes requests go to Gemma 4 in the cloud while the internet is reachable, and fall back to the laptop if the connection drops. Student tutor chat always stays on the laptop.

---

## Architecture

```mermaid
graph TD
    subgraph DESKTOP["Windows App (desktop.py)"]
        LAUNCH["OptiLearn.vbs\nStart Menu shortcut"]
        WEBVIEW["pywebview window\n(Edge WebView2)"]
        FIRSTRUN["First-launch screen\n(install Ollama · download model)"]
    end

    subgraph STUDENT_DEVICES["Student Devices (any browser on LAN)"]
        PHONE["Phone / Tablet\nPWA (installable)"]
    end

    subgraph NETWORK["Network Layer"]
        MDNS["mDNS (zeroconf)\noptilearn.local"]
        DNS["Captive Portal DNS (dnslib)\nredirects all HTTP to OptiLearn"]
        QR["QR Code enrollment"]
        TLS["Self-signed TLS cert\n(all LAN IPs as SANs)\nenables mic access on HTTPS :8443"]
    end

    subgraph SERVER["FastAPI Server (uvicorn :8000 / :8443)"]
        direction TB

        subgraph MIDDLEWARE["Middleware"]
            CAPTIVE_MW["CaptivePortalMiddleware\nredirects Apple/Google/Firefox probes"]
        end

        subgraph ROUTES["Route Modules (16)"]
            R_AUTH["auth\nbcrypt passwords · student PIN"]
            R_CHAT["chat\nSSE streaming tutor"]
            R_SESS["sessions"]
            R_QUIZ["quiz"]
            R_F1["feature1\nTranslate & Learn · TTS"]
            R_TRANS["translate · live_class\nASR, translate, notes"]
            R_LQHOST["live_quiz\nWebSocket quiz game"]
            R_TEACH["teacher · dashboard · teacher_quiz"]
            R_MAT["materials\nupload · OCR"]
            R_PERSONA["persona\nBeyond Presence avatars"]
            R_NET["network\nheartbeat · QR · info"]
            R_SETTINGS["settings"]
            R_STUD["students"]
        end

        subgraph SERVICES["Core Services"]
            MC["model_client.py\nAI Router"]
            SCHED["model_scheduler.py\nPriority Lanes"]
            FAISS["faiss_store.py\nFAISS index\n(multilingual-e5-small)"]
            DB["db.py\nSQLite · aiosqlite"]
            TTS["tts_client.py\nMMS-TTS"]
            ASR["whisper_client.py\nWhisper (transformers)"]
            OCR["ocr_client.py\nPaddleOCR"]
            TRACKER["client_tracker.py\nconnected students"]
            JOBS["job_manager.py\nbackground jobs"]
            TELEM["telemetry.py\nAI trace logging"]
            CACHE["generated_cache.py\ntranslations · notes"]
            CTX["context_prep.py\nbuild tutor context"]
        end

        subgraph TOOLS["Tutor Tools (called by the model)"]
            T1["detect_language\n(langdetect)"]
            T2["retrieve_curriculum\n(FAISS top-3)"]
            T3["generate_quiz\n(structured JSON)"]
        end

        HEALTH["/api/health\n/api/diagnostics/performance\n/api/jobs"]
        SPA["SPA Catch-all\nserves frontend/dist/"]
    end

    subgraph AI["AI / Inference"]
        OLLAMA["Ollama (local)\nGemma 4 E2B :11434"]
        GEMINI["Gemini API (optional, online)\nGemma 4 cloud model"]
        CB["Circuit Breaker\n(trips on repeated cloud failures)"]
    end

    subgraph FRONTEND["React Frontend (Vite · PWA · Workbox)"]
        direction TB
        APP["App.jsx\nRouter · AuthContext · heartbeat"]

        subgraph STUDENT_SCREENS["Student Screens"]
            S1["StudentHome"]
            S2["StudentSession\n(tutor chat · image upload)"]
            S3["LiveTranslator\n(live class translation)"]
            S4["TranslateLearn\n(material translator)"]
            S5["MaterialUpload"]
            S6["CoursesPage · CoursePage"]
            S7["AssignmentsPage · GradesPage\nCalendarPage · AnnouncementsPage"]
            S8["StudentProgress · StudentProgressPage"]
            S9["LiveQuizPlay · LiveQuizJoin\nLiveQuizCodeEntry"]
        end

        subgraph TEACHER_SCREENS["Teacher Screens"]
            T_1["TeacherDashboard\n(heatmap · alerts · roster)"]
            T_2["TeacherQuizBuilder"]
            T_3["LiveQuizHost"]
            T_4["LiveClassTeacherPanel"]
            T_5["DiagnosticsPanel"]
        end

        SETUP_SCR["SetupScreen\n(first teacher account)"]
        OFFLINE_SCR["OfflineScreen"]
    end

    subgraph STORAGE["Local Storage"]
        SQLITE[("SQLite DB\nstudents · sessions · messages\nmastery · quiz_results\nteachers · cache · materials")]
        FAISS_IDX[("FAISS Index\ncurriculum.index\ncurriculum_meta.json")]
        CURRICULUM[("curriculum/\nplain-text passages")]
        MODELS[("models/ or Hugging Face cache\nWhisper · embeddings · voices")]
        PADDLE[("~/.paddleocr/\nPaddleOCR model cache")]
        FONTS[("data/fonts/\nNoto TTFs\nArabic · Sinhala · Tamil\nAmharic · Devanagari · Bengali\nMyanmar · Thai")]
        SSL_CERT[("data/ssl/\ncert.pem · key.pem")]
    end

    subgraph EXTERNAL["External (online only)"]
        GEMINI_API["Google Gemini API\ngoogle-genai SDK"]
        BEYONDP["Beyond Presence API\n6 avatar personas"]
        OLLAMA_REG["Ollama Registry\n(model download)"]
    end

    LAUNCH --> WEBVIEW
    WEBVIEW -->|"runs in-process"| SERVER
    WEBVIEW -->|"Ollama or model missing"| FIRSTRUN
    FIRSTRUN -->|"POST /api/pull"| OLLAMA

    PHONE -->|"WiFi hotspot"| MDNS
    PHONE -->|"WiFi hotspot"| DNS
    DNS -->|"all HTTP to :8000"| SERVER
    MDNS -->|"optilearn.local"| SERVER
    QR -->|"enrollment URL"| PHONE
    TLS -->|"HTTPS :8443\n(mic access)"| PHONE

    APP -->|"REST / SSE / WS\n:8000"| SERVER

    SERVER --> CAPTIVE_MW

    R_CHAT --> MC
    R_CHAT --> CTX
    R_CHAT --> TOOLS
    R_F1 --> MC
    R_F1 --> TTS
    R_TRANS --> ASR
    R_TRANS --> MC
    R_TRANS --> JOBS
    R_LQHOST -->|"WebSocket"| TRACKER
    R_MAT --> OCR
    R_MAT --> FAISS
    R_TEACH --> DB
    R_TEACH --> JOBS
    R_PERSONA --> BEYONDP
    R_NET --> TRACKER
    R_AUTH --> DB

    T2 --> FAISS
    T3 --> MC

    MC --> SCHED
    SCHED -->|"TUTOR lane\n(always local)"| OLLAMA
    SCHED -->|"TRANSLATION / NOTES / ADMIN lanes"| CB
    CB -->|"key set, online, healthy"| GEMINI
    CB -->|"tripped / offline / no key"| OLLAMA
    GEMINI --> GEMINI_API

    FAISS --> FAISS_IDX
    FAISS --> CURRICULUM
    DB --> SQLITE
    TTS --> MODELS
    ASR --> MODELS
    FAISS --> MODELS
    OCR --> PADDLE
    SERVER -->|"PDF export"| FONTS
    SERVER -->|"startup"| SSL_CERT

    OLLAMA_REG -->|"model download"| OLLAMA

    APP --> STUDENT_SCREENS
    APP --> TEACHER_SCREENS
    APP --> SETUP_SCR
    APP --> OFFLINE_SCR
```

---

## Getting Started

### Option 1: Windows App (for teachers)

A normal Windows installer. No Python, Node.js or terminal needed.

1. Download **`OptiLearn-Setup-<version>.exe`** (about 1.5 GB) from [Releases](https://github.com/Ilakiancs/OptiLearn/releases). If no installer is listed there yet, use Option 2.
2. Double-click it. Windows SmartScreen may say "Windows protected your PC" because the installer is not code-signed yet: click **More info**, then **Run anyway**.
3. Follow the installer. It installs for your Windows account only (no administrator password), under `%LOCALAPPDATA%\Programs\OptiLearn`. Leave **"Let student phones and tablets connect"** ticked: Windows asks for permission once, to add a firewall rule. Installing takes about 4 minutes.
4. Open OptiLearn from the Start Menu or desktop. On first launch it checks for the AI:
   - If **Ollama** is not installed, click **Install Ollama**. It downloads and installs it for you.
   - Then click **Download the AI model** to get Gemma 4 (about 7 GB, one time only, needs internet). A progress bar shows how far it has got. You can also choose **Continue without the AI tutor for now** and do this later.
5. Create the teacher account on the first screen. From then on, OptiLearn opens straight into the classroom, with no internet needed.

Uninstall from **Settings > Apps**. Setup asks whether to keep classroom data (students, progress, uploads) for a later reinstall; the default is to keep it.

#### Requirements (Windows app)

| | Minimum | Recommended |
|---|---|---|
| Windows | 10 (version 1809) or 11, 64-bit | 11 |
| RAM | 8 GB (slow) | 16 GB |
| Disk | 20 GB free | 30 GB |
| GPU | not required | improves speed |

The disk figure covers the app and its bundled Python and models, plus Ollama and the Gemma 4 E2B model (7.2 GB). The larger E4B model is 9.6 GB.

---

### Option 2: Run from Source (developers, Linux, macOS)

Needs Python 3.11 (tested), Node.js 18+ with npm or pnpm, and [Ollama](https://ollama.com/download).

```bash
git clone https://github.com/Ilakiancs/OptiLearn
cd OptiLearn/optilearn

# One-shot setup (Linux / macOS, or Git Bash on Windows)
chmod +x scripts/setup.sh scripts/start.sh
./scripts/setup.sh

# Offline speech recognition, voices and search models (about 3.5 GB, once)
.venv/bin/python scripts/download_models.py

# Build the frontend
cd frontend && npm install && npm run build && cd ..

# Start
./scripts/start.sh
# prompts for the teacher account on first run
```

Open `http://localhost:8000`. Students connect at `http://192.168.137.1:8000` over the hotspot.

**Windows (PowerShell):** install [Python 3.11](https://www.python.org/downloads/) (tick "Add python.exe to PATH" or use the `py` launcher), [Node.js 18+](https://nodejs.org/) and [Ollama](https://ollama.com/download), then:

```powershell
git clone https://github.com/Ilakiancs/OptiLearn
cd OptiLearn\optilearn

py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python scripts\download_models.py   # offline speech, voices and search models
ollama pull gemma4:e2b

cd frontend; npm install; npm run build; cd ..

.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` and create the teacher account. No `.env` file is needed for the local Ollama tutor.

To run the desktop window instead of a browser: `.venv\Scripts\python desktop.py`. It serves HTTP on 8000 and HTTPS on 8443 and shows the same first-launch screen as the Windows app.

**Windows classroom deployment from source:** once `.venv` exists, right-click `start_admin.bat` and choose **Run as administrator**. It opens firewall ports 8000 (HTTP), 8443 (HTTPS, for the microphone) and 53 (hotspot DNS), sets up hotspot DNS, builds the frontend, and starts the server on 8000 and 8443 (`python -m app.serve`).

#### Requirements (from source)

| | Minimum | Recommended |
|---|---|---|
| RAM | 8 GB (slow) | 16 GB |
| Disk | 15 GB free | 25 GB |
| Python | 3.11 | 3.11 |
| Node.js | 18+ | 20+ |
| Ollama | latest | latest |
| GPU | not required | improves speed |

---

## Offline vs Online Mode

OptiLearn works fully offline. Online mode is optional and only changes where some batch tasks run.

| | Offline mode | Auto mode |
|---|---|---|
| **AI model** | Gemma 4 E2B/E4B via Ollama on the laptop | Same, plus a Gemma 4 cloud model for some tasks |
| **Needs** | Nothing | `GEMMA_26B_API_KEY` in `.env` and a working internet connection |
| **Student tutor chat** | Local | Local (never sent to the cloud) |
| **Translation, notes, admin tasks** | Local | Cloud while the internet is reachable; local if it drops |
| **Live class transcription** | Local Whisper | Local Whisper |
| **Default** | `USE_LOCAL_OLLAMA=true` (the default) | `USE_LOCAL_OLLAMA=false` |

The teacher can switch between `offline` and `auto` from the network status pill in the app, or with `POST /api/settings/network-mode`. The switch is saved and needs no restart. Without a cloud key, `auto` behaves the same as `offline`.

---

## Offline Classroom Setup (Step by Step)

If you use the Windows app, steps 1 and 2 are done for you by the first-launch screen.

### 1. Install Ollama and the model

Download from [ollama.com](https://ollama.com) and install. Then pull the model:

```bash
ollama pull gemma4:e2b    # 7.2 GB download, the default
ollama pull gemma4:e4b    # 9.6 GB download, better reasoning, needs more RAM
```

### 2. Configure `.env` (optional)

The defaults already use local Ollama. To change models:

```env
USE_LOCAL_OLLAMA=true
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL_FAST=gemma4:e2b
OLLAMA_MODEL_DEEP=gemma4:e4b
OLLAMA_TUTOR_MODEL=gemma4:e2b
```

### 3. Create the WiFi hotspot

- **Windows:** Settings > Network & internet > Mobile hotspot > On
- **Linux:** `nmcli device wifi hotspot ssid OptiLearn password classroom123`
- **macOS:** System Settings > General > Sharing > Internet Sharing

### 4. Start OptiLearn

- **Windows app:** open OptiLearn from the Start Menu.
- **From source:** `./scripts/start.sh` (Linux/macOS), or run `start_admin.bat` as administrator on Windows.

Students open any browser and go to `http://192.168.137.1:8000`, or scan the QR code from Teacher Dashboard > Network. Use the HTTPS address (port 8443) for features that need the microphone; the browser will warn once about the self-signed certificate.

---

## First-Time Teacher Setup

The first screen of the app asks for the teacher's display name, username, email (optional) and password. You can also go to `/setup` in the browser while the server is running.

From source, `scripts/start.sh` asks the same questions in the terminal:

```
Display name: Ms. Tharushi
Username: teacher
Email (optional): tharushi@school.lk
Password: ••••••••
```

Students create their own accounts from the student sign-up screen (name, username, grade, language, 4-digit PIN). The teacher can reset a student's PIN from the dashboard.

**Forgot your password?** (from source)
```bash
./scripts/reset-admin.sh    # options: reset password, create new admin, or wipe DB
```

---

## Environment Variables

Config lives in `optilearn/.env` (created from `.env.example` during setup). The Windows app keeps its `.env` in the install folder. All variables are optional.

| Variable | Default | Description |
|---|---|---|
| `USE_LOCAL_OLLAMA` | `true` | Starting network mode: `true` = offline, `false` = auto. The in-app switch overrides it |
| `GEMMA_26B_API_KEY` | _(empty)_ | Google AI Studio key for the cloud path. Leave blank to stay fully local |
| `GEMMA_26B_MODEL` | `gemma-4-31b-it` | Cloud model ID |
| `GEMMA_API_KEY` | _(empty)_ | Older key setting, shown on the settings screen. Cloud routing uses `GEMMA_26B_API_KEY` |
| `BEY_API_KEY` | _(empty)_ | Beyond Presence key, enables the AI voice avatar |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server address |
| `OLLAMA_TUTOR_MODEL` | `gemma4:e2b` | Model for student tutor chat |
| `OLLAMA_MODEL_FAST` | `gemma4:e2b` | Model for most other routes |
| `OLLAMA_MODEL_DEEP` | `gemma4:e4b` | Model for heavier reasoning (optional) |
| `WHISPER_HF_MODEL` | `openai/whisper-tiny` | Speech recognition model for live class (Sinhala and Tamil lessons use their own models) |
| `SINHALA_VOICE` | `sinhala-dialog-m1` | Sinhala read-aloud voice folder under `models/tts` (see Sinhala and Tamil below) |
| `EMBED_MODEL` | `intfloat/multilingual-e5-small` | Embedding model for curriculum search. Changing it re-indexes the stored passages on the next start |
| `HF_LOCAL_FILES_ONLY` | `true` | Never contact Hugging Face at runtime; load models from disk |
| `DB_PATH` | `./data/optilearn.db` | SQLite database |
| `FAISS_INDEX_PATH` | `./data/curriculum.index` | Curriculum vector index |
| `CURRICULUM_DIR` | `./data/curriculum` | `.txt` lesson files |
| `MATERIALS_DIR` | `./data/materials` | Teacher-uploaded files |
| `HOST` | `0.0.0.0` | Server bind address |
| `PORT` | `8000` | HTTP port |
| `HTTPS_PORT` | `8443` | HTTPS port (needed for the microphone over LAN) |

`POST /api/settings/api-keys` updates `GEMMA_API_KEY`, `BEY_API_KEY` and the starting network mode without a restart. Set `GEMMA_26B_API_KEY` in `.env` and restart to enable the cloud path.

---

## Project Structure

```
OptiLearn/
├── optilearn/                     ← The application
│   ├── app/
│   │   ├── main.py                ← FastAPI app + startup
│   │   ├── api/routes/            ← One file per area (chat, teacher, students, …)
│   │   ├── core/
│   │   │   ├── config.py          ← All settings via pydantic-settings + .env
│   │   │   ├── glossary.py        ← Sinhala and Tamil school terms for prompts and checks
│   │   │   ├── glossary/          ← school_terms.json (built from the official glossaries)
│   │   │   └── prompts.py         ← Trauma-aware system prompts
│   │   └── services/
│   │       ├── model_client.py    ← AI router: Ollama or the cloud model
│   │       ├── db.py              ← SQLite + async helpers
│   │       ├── faiss_store.py     ← Curriculum vector search
│   │       ├── whisper_client.py  ← Live class speech recognition
│   │       ├── ocr_client.py      ← Reading text from photos
│   │       ├── tts_client.py      ← Text-to-speech (MMS voices)
│   │       └── sinhala_voice.py   ← Sinhala text-to-speech (ONNX)
│   ├── frontend/                  ← React SPA (Vite + PWA)
│   ├── data/curriculum/           ← Add .txt lesson files here
│   ├── desktop.py                 ← Desktop window + first-launch setup (used by the Windows app)
│   ├── OptiLearn.vbs              ← Starts desktop.py without a console window
│   ├── packaging/windows/         ← Windows installer build (build_installer.py, OptiLearn.iss)
│   ├── scripts/
│   │   ├── download_models.py     ← Offline models for running from source
│   │   ├── export_sinhala_voice.py ← Builds the Sinhala voice for models/tts
│   │   ├── glossary/              ← Builds school_terms.json; review.csv for reviewers
│   │   ├── setup.sh               ← One-shot developer setup
│   │   ├── start.sh               ← Start server + first-run teacher setup
│   │   ├── stop.sh                ← Stop server
│   │   └── reset-admin.sh         ← Reset password / wipe DB
│   └── start_admin.bat            ← Windows classroom launcher (from source)
│
├── desktop/                       ← Earlier Electron wrapper (not used by the Windows installer)
│
└── finetuning/                    ← QLoRA fine-tuning experiment
    ├── 01_prepare_dataset.py
    ├── 02_finetune.py             ← Unsloth + Gemma 4
    ├── 03_evaluate.py
    ├── 04_export.py               ← GGUF export for Ollama
    ├── FINDINGS.md                ← Benchmark results
    └── data/                      ← 2,109 real tutoring conversations + 60 evaluation examples
```

---

## API Reference

The main endpoints. The server has over 100; full interactive docs are at `http://localhost:8000/docs` while it is running.

### Health & Auth
| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | System status: Ollama, DB, FAISS, mode |
| GET | `/api/auth/setup-required` | Whether first-time setup is needed |
| POST | `/api/auth/setup` | Create the first teacher account |
| POST | `/api/auth/teacher/login` | Teacher login, returns a session token |
| POST | `/api/auth/student/signup` | Student sign-up with a 4-digit PIN, returns a session token |
| POST | `/api/auth/student/login` | Student login with PIN, returns the student's id, profile and a session token (30 days). After 5 wrong PINs the account waits 30 seconds, doubling up to 15 minutes |
| POST | `/api/auth/student/logout` | End the student's session token |

### Students & Sessions
| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/students` | Create a student without a sign-in (teacher only) |
| GET | `/api/students` | List all students |
| GET | `/api/students/{id}/progress` | Mastery, quiz history, session log |
| POST | `/api/sessions` | Start session |
| POST | `/api/chat` | SSE: streaming AI tutor chat |

### Translate & Learn
| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/feature1/upload` | Upload PDF / image / text |
| POST | `/api/feature1/translate` | SSE: stream translation |
| POST | `/api/feature1/explain` | SSE: stream AI explanation |
| POST | `/api/feature1/ask` | SSE: follow-up questions |
| GET | `/api/feature1/materials/{id}/export` | Download multilingual PDF |

### Teacher
| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/teacher/heatmap` | Students × topics mastery grid |
| GET | `/api/teacher/alerts` | Flagged students |
| GET | `/api/teacher/report` | PDF report |
| POST | `/api/materials/upload` | Upload + index teaching material |
| POST | `/api/teacher/quiz` | Create quiz |

### Settings
| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/settings/network-mode` | Current mode + network status |
| POST | `/api/settings/network-mode` | Set `offline` or `auto` |
| POST | `/api/settings/api-keys` | Update keys and starting mode without a restart |

---

## Adding Curriculum

The easiest way is **Material Upload** in the teacher dashboard: uploaded files are indexed straight away, no restart needed.

To add plain-text lessons in bulk (from source), put `.txt` files in `optilearn/data/curriculum/`, one topic per file, 300 to 800 words:

```
math_fractions_grade3.txt
science_water_cycle_grade5.txt
history_refugees_grade7.txt
```

Then rebuild the index from the `optilearn/` folder:
```bash
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python data/scripts/build_index.py
```

Rebuilding replaces the index, so material uploaded through the dashboard will need uploading again.

---

## Sinhala and Tamil

Every feature works in Sinhala and Tamil. These pieces make that reliable offline:

| Area | How it works | Source |
|---|---|---|
| School terms | Translations, explanations, quizzes and the tutor are given the standard Sinhala and Tamil terms for the subject words in the text. A live class or lesson-notes translation that leaves them out is retried once | [Department of Official Languages glossaries](https://www.languagesdept.gov.lk/) |
| Live class speech | Sinhala lessons use a Whisper small model fine-tuned for Sinhala (15.5% word error on unseen speakers); Tamil lessons use one fine-tuned for Tamil. Other languages use Whisper tiny | [SinhaSpeech](https://huggingface.co/SinhaSpeech/whisper-small-sinhala-run12-best) (University of Moratuwa, Apache-2.0), [vasista22](https://huggingface.co/vasista22/whisper-tamil-small) (IIT Madras SPRING Lab, Apache-2.0) |
| Read-aloud | Sinhala uses a voice recorded and trained in Sri Lanka, run with ONNX Runtime. Tamil uses MMS. Numbers and fractions are spoken as words | [Dialog Axiata and the Dialog - University of Moratuwa Research Lab](https://huggingface.co/dialoglk) (MPL-2.0), [MMS](https://huggingface.co/facebook/mms-tts-tam) |
| Curriculum search | A Sinhala or Tamil question finds the matching English lesson: the search model was trained on both languages | [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) (MIT) |
| Photos and PDFs | PaddleOCR has no Sinhala model, so Sinhala photos, unclear OCR results and PDFs typed in legacy FM or Bamini fonts are read by the vision model instead of returning garbled text | |

**Reviewing the school terms.** `optilearn/scripts/glossary/build_glossary.py` looks up each English term in `school_terms_en.txt` in the official glossaries and keeps the Sinhala and Tamil terms most of them agree on. Nothing is machine-translated. It writes `app/core/glossary/school_terms.json` for the app and `scripts/glossary/review.csv` for reviewers. The CSV shows how many glossaries agree, the other options, and which glossaries each term came from. Terms marked "check meaning" came from a related glossary (for example Surveying for "angle") because the subject's own glossary lacked them. The app does not use these until a reviewer confirms them, since a term from another field can carry another meaning. To apply corrections, save the reviewed terms as `app/core/glossary/school_terms_reviewed.json` (same format as `school_terms.json`, with `"reviewed": true`). Entries there override the built ones and can add new terms. The number words in `app/services/number_words.py` should be checked the same way.

**Changing the Sinhala voice.** Four voices are published: F1, F2 (female), M1 and M2 (male). M1 was the easiest to understand in our tests, measured by transcribing its speech back to text. To use another, run `python scripts/export_sinhala_voice.py --voice F2` and set `SINHALA_VOICE=sinhala-dialog-f2` in `.env`.

---

## Building the Windows Installer

Everything is in `optilearn/packaging/windows/`. On a Windows machine with Python 3.9+, Node.js (pnpm or npm) and [Inno Setup 6](https://jrsoftware.org/isinfo.php):

```powershell
cd optilearn
.venv\Scripts\python packaging\windows\build_installer.py --version 1.1.0
```

The script:

1. Downloads a standalone Python 3.11 (pinned by SHA-256) and installs `requirements.txt` into it. A normal venv can't be shipped because it points back at the build machine's Python.
2. Builds the frontend and copies the app.
3. Bundles the Whisper models (including the Sinhala and Tamil ones, saved at half precision), the embedding model, the MMS voices and the Sinhala voice into `models/`, so the app works offline from first launch. The Sinhala voice is exported once with Coqui TTS in a separate environment under `build/cache`; Coqui is not shipped. `--no-language-speech` and `--no-voices` leave these out to make a smaller installer.
4. Pre-builds the curriculum search index and runs a smoke test with the bundled Python.
5. Compiles `OptiLearn.iss` into `packaging/windows/dist/OptiLearn-Setup-<version>.exe`.

The first build takes a while (mostly the package install). `--reuse-python` skips it on later builds, and `--stage-only` stops before Inno Setup. Ollama and the Gemma model are not bundled; the first-launch screen installs them. The installer is not code-signed yet.

---

## Model Fine-Tuning

The `finetuning/` directory contains an Unsloth QLoRA pipeline that specializes Gemma 4 on trauma-aware, multilingual tutoring, and a report of the results.

**What we found:** after QLoRA fine-tuning on 11,500+ synthetic, template-generated examples, the base Gemma 4 model with a carefully written system prompt scored higher on every measured dimension (Socratic quality, language compliance, trauma-aware tone). OptiLearn therefore ships the base model with that prompt. See [`finetuning/FINDINGS.md`](finetuning/FINDINGS.md) for the numbers and what we would change next.

**Data:** `finetuning/data/` holds 2,109 real multi-turn tutoring conversations and 60 held-out evaluation examples. The synthetic set is generated on demand by `01_prepare_dataset.py`.

**Run on Kaggle (A100 GPU, about 3.5 hours):** open `finetuning/kaggle_notebook.ipynb` in a Kaggle notebook, enable the GPU, add `HF_TOKEN` and `HF_USERNAME` as secrets, and run all cells. Details in [`finetuning/README.md`](finetuning/README.md).

**Try a fine-tuned model:**
```bash
ollama create optilearn-gemma4 -f finetuning/Modelfile
# then set OLLAMA_TUTOR_MODEL=optilearn-gemma4 in .env
```

---

## Troubleshooting

**Students can't connect over the hotspot**
Windows app: make sure the firewall option was ticked during install (re-run the installer to add it). From source: run `start_admin.bat` as administrator; it opens ports 8000, 8443 and 53. Check the hotspot IP with `ipconfig` and use the QR code from Teacher Dashboard > Network.

**"Windows protected your PC" when running the installer**
The installer is not code-signed yet. Click **More info**, then **Run anyway**.

**The first-launch screen says the model download failed**
The download needs internet and about 7 GB of free disk space. Click **Try again**; Ollama resumes where it stopped.

**Ollama not responding**
Run `ollama list` to confirm the model is downloaded. If not: `ollama pull gemma4:e2b`. Check Ollama is running: `curl http://localhost:11434/api/version`.

**Cloud mode not being used**
Cloud routing needs `GEMMA_26B_API_KEY` in `.env` (then restart), the network mode set to `auto`, and a working internet connection. Student tutor chat always stays local.

**App problems in the Windows app**
Logs are in the install folder (`%LOCALAPPDATA%\Programs\OptiLearn`): `optilearn_desktop.log` (window and startup) and `optilearn.log` (server). Include both when reporting a problem.

**Frontend not reflecting changes** (from source)
Re-run `npm run build` inside `optilearn/frontend/`, then restart the server.

**Forgot teacher password** (from source)
```bash
./scripts/reset-admin.sh
```

**Port 8000 in use**
`lsof -ti:8000 | xargs kill` (Linux/macOS) or `netstat -ano | findstr :8000` then `taskkill /PID <pid> /F` (Windows).

**No spoken audio for a language**
Offline voices are included for Sinhala, Tamil, Somali and Bengali. Other languages use the browser's own text-to-speech voice, which depends on the voices installed on the student's device. From source, run `python scripts/download_models.py` once to get the offline voices.

---

## Design Principles

**Trauma-aware language.** The tutor prompts steer the model away from shaming words such as "wrong", "incorrect", "failed" and "mistake", and towards phrases like "not quite" and "let's try again". The fine-tuning benchmark scored this as one of its three dimensions.

**Student chat never leaves the device.** The `tutor_fast` model profile never uses the cloud. Even in auto mode, tutoring conversations run on the local Gemma 4 model. The cloud is only used for translation, notes and admin tasks, and only when the teacher has added a cloud key.

**Simple accounts for students.** Students sign up with a name, username, grade, language and a 4-digit PIN. No email, no app install. Designed for classrooms where students may not have personal email addresses or their own devices.

**Single process at runtime.** One `uvicorn` process serves the React app, the API, SSE streams, speech, and the FAISS index. No Redis, no Celery, no PostgreSQL.

---

## Built With

- [Gemma 4](https://ai.google.dev/gemma): on-device AI via Ollama
- [Ollama](https://ollama.com): local model runtime
- [FastAPI](https://fastapi.tiangolo.com): async Python API
- [React](https://react.dev) + [Vite](https://vitejs.dev): frontend
- [SQLite](https://sqlite.org): database
- [FAISS](https://github.com/facebookresearch/faiss): curriculum vector search
- [Whisper](https://huggingface.co/openai/whisper-tiny): live class speech recognition
- [SinhaSpeech](https://huggingface.co/SinhaSpeech/whisper-small-sinhala-run12-best) (University of Moratuwa) and [vasista22/whisper-tamil-small](https://huggingface.co/vasista22/whisper-tamil-small) (IIT Madras SPRING Lab): Sinhala and Tamil speech recognition
- [SinhalaVITS voices](https://huggingface.co/dialoglk) (Dialog Axiata and the Dialog - University of Moratuwa Research Lab, MPL-2.0): Sinhala text-to-speech
- [MMS-TTS](https://huggingface.co/facebook/mms-tts): offline text-to-speech for Tamil, Somali and Bengali (CC-BY-NC 4.0)
- [Department of Official Languages, Sri Lanka](https://www.languagesdept.gov.lk/): glossaries of technical terms for Sinhala and Tamil
- [ONNX Runtime](https://onnxruntime.ai): runs the Sinhala voice
- [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR): reading text from photos
- [pywebview](https://pywebview.flowrl.com) + [Inno Setup](https://jrsoftware.org/isinfo.php): Windows desktop app and installer
- [Unsloth](https://github.com/unslothai/unsloth): fine-tuning pipeline

---

## License

OptiLearn by Chanitha Abeygunawardena, Ilakian Puvanendra, Sasiru Virajith. This project is licensed under the [MIT License](LICENSE).

---

Built with 🤍 for 100M+ students in crisis. By students for students.

[Website](https://opti-learn.com/) · [Technical Architecture](https://miro.com/app/board/uXjVHSbGyBQ=/?focusWidget=3458764672167765361&embedMode=view_only_without_ui&embedId=351779570391) · [Launch Video](https://youtu.be/xBmYVeZDUVs) · [Demo Video](https://youtu.be/9Bj8oELbPkk?si=L6l9JOQh8E9GYfeL) 

*OptiLearn · Opti5 Labs*
