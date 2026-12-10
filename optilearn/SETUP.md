# OptiLearn Setup

The full, current setup guide is in the main [README](../README.md). This page only
points to the right part of it, so the two can never disagree.

| I want to... | Read |
|---|---|
| Install OptiLearn on a Windows laptop for a classroom | [Getting Started: Windows App](../README.md#option-1-windows-app-for-teachers) |
| Run OptiLearn from source (developers, Linux, macOS, Windows) | [Getting Started: Run from Source](../README.md#option-2-run-from-source-developers-linux-macos) |
| Set up the offline classroom (Ollama, hotspot, student devices) | [Offline Classroom Setup](../README.md#offline-classroom-setup-step-by-step) |
| Choose offline or online mode | [Offline vs Online Mode](../README.md#offline-vs-online-mode) |
| Change settings in `.env` | [Environment Variables](../README.md#environment-variables) |
| Add curriculum lessons and rebuild the search index | [Adding Curriculum](../README.md#adding-curriculum) |
| Build the Windows installer | [Building the Windows Installer](../README.md#building-the-windows-installer) |
| Fix a problem | [Troubleshooting](../README.md#troubleshooting) |

## In short

- **No API key is needed.** OptiLearn is offline-first: the AI tutor runs on the
  laptop through [Ollama](https://ollama.com/download). A Google AI Studio key
  (`GEMMA_26B_API_KEY`) is optional and only moves some batch tasks to the cloud
  when the internet is available.
- **The AI model** is Gemma 4 from the public Ollama library:
  `ollama pull gemma4:e2b` (the default, 7.2 GB) or `ollama pull gemma4:e4b`.
- **No `.env` file is needed** for local use. Every setting has a working default;
  `.env.example` lists the ones you can change.
- **The search index script** is `data/scripts/build_index.py`, run from the
  `optilearn/` folder.
