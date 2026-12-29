# E-Waste Edge Agent

The Edge Agent is a local FastAPI dashboard that reuses
`edge.vision.ip_webcam.AndroidIpWebcam`,
`edge.vision.classifier.load_trained_model` / `predict_image`, and
`edge.controller.Esp32Controller`. It streams live camera frames, runs the
existing classifier periodically, monitors ESP32 status and sensors, and sends
operator-submitted records to the existing backend API.

Predictions never trigger movement by themselves. The operator selects and
visually confirms a category, then chooses **Run reviewed sort**. The agent
requires a fresh prediction, IR2 active and the conveyor stopped. It waits for
the matching firmware completion event. A new sort requires IR2 to clear.
The record form remains available for separately submitting backend records.
Homing, software stop and reset are available in the controller panel. Enter
only a verified homing direction and step limit. A physical emergency stop is
still required for safe commissioning.

Before hardware sorting, measure all six `BIN_POSITION_STEPS` and the four
servo angles in `firmware/esp32/include/Config.h`. Unset values prevent sorting.
Verify holding current, servo travel, gate clearance and timed dwell periods
before enabling hardware. A completed event confirms the commanded sequence,
without physical position or object-release feedback.

## Windows setup

Use 64-bit Python 3.10–3.12 and PowerShell. From the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r edge/agent/requirements.txt
```

The existing TensorFlow dependency is required for AI predictions. TensorFlow
lists Python 3.9–3.12 as supported and documents native Windows CPU packages;
recent TensorFlow GPU support on Windows uses WSL2. See the
[official TensorFlow installation guide](https://www.tensorflow.org/install/pip)
if installation fails on a particular Windows/Python combination.

The trained model is expected at
`edge/vision/models/e_waste_classifier.keras` with its adjacent
`.metadata.json` file. The current local workspace has the trained weights as a
local artifact, but `edge/vision/models/` is Git-ignored, so a fresh checkout
may not include them. If the weights are absent, the dashboard still starts and
simulation/camera setup remain available, but AI status will say `UNAVAILABLE`
until the model is supplied at that path. The agent does not train or recreate
model weights.

## Start the services

Start the existing backend in one PowerShell window from the repository root:

```powershell
python -m pip install -r backend/requirements.txt
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

In another PowerShell window, start the edge dashboard:

```powershell
python -m edge.agent.main
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). The server binds only to
`127.0.0.1` and rejects non-loopback hosts and cross-origin browser requests.
Keep it local; do not proxy or expose this service to a network. The backend
URL defaults to `http://127.0.0.1:8000`; override it with
`$env:EWASTE_BACKEND_URL = "http://127.0.0.1:8000"` before starting the agent.

## Camera operation

Start the Android IP Webcam server on the phone and keep the phone and computer
on the same network. Copy the current MJPEG URL shown by the app into the
dashboard. The URL is intentionally entered at runtime because it can change
each time the phone server starts. The agent saves the last URL in
`edge/agent/config.json` (ignored by Git); `EDGE_AGENT_CONFIG` can point to a
different local JSON config file. `ANDROID_IP_WEBCAM_URL` is used as the initial
value only when no config file exists.

Use **Test connection** to fetch a frame without changing the current stream,
**Connect** to save and use the entered URL, and **Disconnect** to stop the
stream. The existing camera client reconnects after interruptions. The
dashboard shows a stale/reconnecting state while it waits for frames.

## AI review and records

The trained model loads once when the application starts. Incoming frames use
the classifier's existing preprocessing, confidence threshold, candidate, and
`Others` low-confidence fallback. Predictions are rate-limited to one per
second by default. The dashboard labels confidence as a **model score**, not
accuracy. `Others` or any below-threshold result is marked **NEEDS REVIEW**.

No prediction is automatically sent to the backend. In **Record reviewed
item**, choose a category and status, then submit. For `success`, the operator
must explicitly confirm that the category was reviewed and that sorting was
completed manually. This interface does not operate the machine. Pending
uncertain results can be submitted as `Others` / `needs_review` and do not
create inventory in the backend.

The destination is the existing backend's `POST /sorting-events` endpoint.
Backend outages are shown as a submission error; the agent does not silently
claim a record was saved.

## ESP32 monitoring and simulation

Simulation mode is the default and uses the existing controller mock, so the
dashboard runs without hardware. To read from an ESP32, choose **ESP32 USB
serial (read-only)**, enter its OS-reported port (for example `COM3`), and
connect. The agent only requests controller status and reads sensor events; it
has no machine-motion endpoint. Disconnect or return to simulation at any
time. `EDGE_AGENT_ESP32_PORT` and `EDGE_AGENT_SIMULATION=false` can select the
initial hardware monitor on startup.

## Tests

From the repository root, install the agent requirements above and run:

```powershell
python -m pytest edge/agent/tests -q
```

The tests use fake camera/model/backend services and the existing ESP32 mock;
they do not require or exercise physical hardware.
