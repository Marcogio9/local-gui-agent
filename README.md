# Autonomous Local GUI Agent Harness

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![PyAutoGUI](https://img.shields.io/badge/Control-PyAutoGUI-brightgreen)](https://github.com/asweigart/pyautogui)
[![Local Inference](https://img.shields.io/badge/Inference-llama.cpp%20%7C%20vLLM-orange)](https://github.com/ggerganov/llama.cpp)

An experimental closed-loop GUI agent harness designed to drive local computer automation through multimodal **Vision-Language Models (VLMs)**. The system continuously captures the physical screen state, evaluates previous outcomes, and executes deterministic mouse and keyboard interactions mapped via **JSON Structured Outputs**.

Designed for privacy-first, fully local execution on consumer hardware with inference backends such as `llama.cpp` or `vLLM` running open-weights vision models (e.g., **Qwen2.5-VL**, **Qwen3.5-VL**).

---

## Key Features

- **Closed-Loop Visual Feedback & Self-Correction:** Rather than executing open-loop command sequences, the agent captures the actual display state at every turn, compares it against the prior expected outcome, and formulates micro-corrections (e.g. adjusting click offsets, recovery keypresses) before taking the next step.
- **Constrained Deterministic Actions:** The model responds via a strictly typed JSON schema specifying observed state, verification status, next action, normalized coordinates, and visual expectation.
- **Normalized Coordinate Space:** Mouse targeting operates on a resolution-invariant $[0, 1000]$ coordinate grid automatically scaled to the host's physical display dimensions.
- **Real-Time HUD Overlay:** A lightweight, non-intrusive transparent Tkinter Heads-Up Display (`AgentHUD`) streams the agent's live reasoning and self-reflection on top of the desktop.
- **Structured Decision Logging:** Comprehensive step-by-step history recording reflections, corrections, thoughts, targets, and execution status (`LiveDecisionLogger`).
- **Hardware Failsafe Protection:** Native `PyAutoGUI` failsafe trigger allows emergency interruption at any time by moving the cursor to any screen corner or via `Ctrl + C`.

---

## Perception-Action Architecture

```mermaid
flowchart TD
    A[Start / Goal Defined] --> B[Capture Screen State\nPyAutoGUI Screenshot]
    B --> C[Encode Base64 Image + User Prompt]
    C --> D[Local VLM Inference\ne.g., llama.cpp server]
    D --> E[Live Stream Reasoning to Tkinter HUD]
    E --> F[Parse Structured JSON Action]
    F --> G{Verify Previous Outcome\nActual vs Expected}
    G -- "Discrepancy Detected" --> H[Formulate Micro-Correction]
    G -- "State Matches" --> I[Select Next Action]
    H --> I
    I --> J[Execute Normalized Mouse / Keyboard Action]
    J --> K{Goal Complete / Finish Action?}
    K -- No --> B
    K -- Yes --> L[Session Finalized & Log Closed]
```

---

## Action Space Specification

The model is constrained to generate valid JSON payloads conforming to the following structure:

| Field | Type | Description |
| :--- | :--- | :--- |
| `actual_state` | `string` | Objective description of what is currently visible on screen. |
| `verification` | `string` | Assessment whether prior expectation materialized (`SÌ` / `NO` / `PARZIALMENTE`). |
| `correzione_necessaria` | `string` | Physical micro-correction if previous action failed (e.g., coordinate offset, `esc`, double-click). |
| `thought` | `string` | Internal tactical reasoning incorporating the correction. |
| `expected_outcome` | `string` | Immediate visual change expected after taking the proposed action. |
| `action` | `string` | One of: `click`, `right_click`, `double_click`, `write`, `press`, `finish`. |
| `point` | `[x, y]` | Coordinate tuple normalized to $[0, 1000]$ range for mouse actions. |
| `text` | `string` | Text string to write or keyboard key to press (e.g., `Return`, `esc`). |

---

## Quickstart

### 1. Prerequisites & Installation

Clone the repository and install the required dependencies:

```bash
git clone https://github.com/Marcogio9/local-gui-agent.git
cd local-gui-agent
python -m venv .venv
# On Windows:
.venv\Scripts\activate
# On Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Launch Local Vision Model Server

Serve your preferred multimodal vision model with an OpenAI-compatible endpoint. For example, using **llama.cpp**:

```bash
# Example launching llama.cpp server with a Vision-Language model (e.g., Qwen2.5-VL / Qwen3.5-VL)
llama-server \
  -m ./models/qwen-vl.gguf \
  --mmproj ./models/mmproj.gguf \
  --port 8080 \
  --host 127.0.0.1 \
  -c 8192
```

### 3. Run the Agent

Run the default test task or specify a custom goal:

```bash
# Launch with default goal (interactive file creation and closing test)
python main.py

# Launch with a custom goal and parameters
python main.py \
  --goal "Apri il browser, cerca le ultime notizie su PyTorch e apri il primo risultato" \
  --max-steps 20 \
  --model "Qwen3.5-4B" \
  --api-url "http://localhost:8080/v1" \
  --delay 5.0
```

#### CLI Options

```text
usage: main.py [-h] [--goal GOAL] [--max-steps MAX_STEPS] [--api-url API_URL]
               [--model MODEL] [--temperature TEMPERATURE] [--delay DELAY]
               [--no-hud] [--log-file LOG_FILE]

options:
  --goal GOAL              Goal / task for the agent to achieve.
  --max-steps MAX_STEPS    Maximum observation-action steps before termination (default: 15).
  --api-url API_URL        Base URL for OpenAI-compatible local server (default: http://localhost:8080/v1).
  --model MODEL            Model identifier served by local engine (default: Qwen3.5-4B).
  --temperature TEMP       Sampling temperature (default: 0.5).
  --delay DELAY            Countdown delay in seconds before starting (default: 4.0).
  --no-hud                 Disable the floating Tkinter HUD overlay.
  --log-file LOG_FILE      File path to save the execution log (default: agent_thoughts.log).
```

---

## Safety & Interruption Controls

Because GUI agents interact with your physical mouse and keyboard:
- **PyAutoGUI Failsafe**: Enabled by default. Slamming your cursor into any of the **four corners of the screen** immediately aborts execution.
- **Manual Termination**: Press `Ctrl + C` in the console to terminate the agent loop gracefully and flush logs.

---

## Repository Structure

```text
local-gui-agent/
├── main.py              # Main CLI entrypoint and orchestrator loop
├── script.py            # Backward-compatible execution script
├── hud.py               # Real-time semi-transparent Tkinter HUD overlay
├── logger.py            # Structured live decision logger (agent_thoughts.log)
├── requirements.txt     # Python dependencies
├── .gitignore           # Ignored temporary files, logs, and venvs
└── README.md            # Project documentation and architecture guide
```

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
