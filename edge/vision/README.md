# Android IP Webcam integration

This module reads the Android IP Webcam app's live MJPEG endpoint, decodes
frames to OpenCV BGR images, and reconnects automatically after a dropped
connection. It can show a live preview or save timestamped JPEG captures.

## Setup

Use Python 3.10 or newer. Start the Android IP Webcam server on the phone and
connect the phone and computer to the same network. Note the server address
shown in the app. The common stream endpoint is
`http://PHONE_IP:8080/video`; use the exact URL shown by the app if its port or
path differs.

From the repository root, create an environment and install the dependencies:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r edge/vision/requirements.txt
```

Set the stream URL in the environment, replacing the example address with the
phone's address:

```sh
export ANDROID_IP_WEBCAM_URL="http://192.168.1.50:8080/video"
```

PowerShell equivalent:

```powershell
$env:ANDROID_IP_WEBCAM_URL = "http://192.168.1.50:8080/video"
```

## Run

From the repository root, show a live preview. Press `c` to save the current
frame or `q`/Escape to quit. Images are written to `edge/vision/captures/`
with a local timestamp in each filename.

```sh
python -m edge.vision.camera
```

Capture one frame without opening a preview:

```sh
python -m edge.vision.camera --capture --output-dir edge/vision/captures
```

Override the configured stream URL or capture directory on the command line:

```sh
python -m edge.vision.camera \
  --url "http://192.168.1.50:8080/video" \
  --output-dir data/captures
```

Connection retries use an exponential delay capped at 15 seconds. The URL,
connection timeout, and read timeout can be supplied when constructing the
client:

```python
from edge.vision import AndroidIpWebcam, save_timestamped_image

with AndroidIpWebcam("http://192.168.1.50:8080/video") as camera:
    frame = camera.capture()
    saved_path = save_timestamped_image(frame, "edge/vision/captures")
    print(saved_path)
```

For a continuous OpenCV pipeline, iterate over `camera.frames()`; every yielded
frame is a BGR `numpy.ndarray`. The iterator reconnects until the camera is
closed or the iterator is closed.

## Five-category e-waste classification

The Keras model is trained on these categories, in this order:

1. PCBs
2. Wires
3. Cells and Batteries
4. Plastic Scrap
5. Scrap Metals

Install the TensorFlow dependency from `requirements.txt` in the same virtual
environment used for camera access. TensorFlow wheel support depends on the
Python version, operating system, and CPU architecture; check the
[official TensorFlow pip installation guide](https://www.tensorflow.org/install/pip)
for the current platform requirements.

### Dataset layout

The prepared image dataset is in the repository root at `dataset/`. Its
`manifest.csv` records each archived image, source filename, object group,
split, and any conversion or exclusion. Training requires `train/` and
`validation/`; `test/` is held out for evaluation. Every split has one folder
for each trained category, using the exact spelling below:

```text
dataset/
  train/
    PCBs/
    Wires/
    Cells and Batteries/
    Plastic Scrap/
    Scrap Metals/
  validation/
    PCBs/
    Wires/
    Cells and Batteries/
    Plastic Scrap/
    Scrap Metals/
  test/
    ...same five category folders...
```

The loader checks for missing, empty, or unexpected category folders and fixes
the label order to the list above. Images of the same physical item are kept in
one split. `Others` is deliberately not a dataset folder or trained class.

### Train, predict, and evaluate

From the repository root, train on your dataset. The small CNN is initialized
from scratch and does not download pretrained weights.

```sh
python -m edge.vision.train \
  --dataset-dir /path/to/dataset \
  --output edge/vision/models/e_waste_classifier.keras \
  --epochs 30 \
  --batch-size 32
```

Predict a single image. Model metadata stores the exact label order and input
size next to the `.keras` file.

```sh
python -m edge.vision.predict \
  --model edge/vision/models/e_waste_classifier.keras \
  --image /path/to/item.jpg
```

### Experimental AI camera preview

With the Android IP Webcam server running and `ANDROID_IP_WEBCAM_URL` set as
described above, start the supervised live preview from the repository root:

```sh
.venv/bin/python -m edge.vision.ai_camera \
  --url "$ANDROID_IP_WEBCAM_URL" \
  --model edge/vision/models/e_waste_classifier.keras \
  --prediction-interval 1.0 \
  --output-dir edge/vision/captures
```

The model is loaded once at startup. The preview classifies the latest camera
frame at most once per interval and uses the shared classifier and the
confidence threshold stored in model metadata (unless overridden with
`--confidence-threshold`). Press `C` to save the current raw camera frame as a
timestamped JPEG; press `Q` or Escape to exit. The overlay shows the camera
and AI status, predicted fallback/category, candidate class, confidence score,
threshold, and review decision. The camera client reconnects after stream
interruptions; a stale stream is shown on the overlay.

This is an experimental, supervised preview. Confidence is a model score, not
accuracy. The current model measured 6.7% accuracy on its 15-image test split,
so predictions are not reliable. Review every item. This interface does not
send predictions to the conveyor, ESP32, or any hardware sorting controller.

Evaluate on a held-out test split (or explicitly choose `--split validation`):

```sh
python -m edge.vision.evaluate \
  --model edge/vision/models/e_waste_classifier.keras \
  --dataset-dir /path/to/dataset \
  --split test
```

Evaluation reports the sample count, accuracy, per-class precision/recall/F1,
confusion matrix, and the coverage and accuracy of the confidence-threshold
policy. These are computed from the supplied data at runtime; no accuracy
results are assumed or bundled.

### Unknown and low-confidence items

Predictions default to a configurable confidence threshold of `0.75`. If the
top score is below the threshold, the result uses `category: "Others"`,
`accepted: false`, and `needs_review: true`. The top trained class remains in
`candidate_category`, and `confidence_scores` contains the five model scores.
Every `Others` fallback requires human review. Override the threshold with
`--confidence-threshold` in the prediction or evaluation commands. Tune it on
your held-out validation data; this threshold is not an accuracy estimate.

The model has five output classes; `Others` is only the low-confidence
fallback, not a learned class. Softmax confidence alone cannot reliably detect
every unfamiliar object, so a confident prediction is not proof that an item
belongs to a known class. Do not trigger sorting from an `Others` result. Route
uncertain or out-of-scope items to human review and validate the model on
representative local data before enabling automatic sorting.
