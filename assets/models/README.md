# Hand Landmarker model

The model bundle is downloaded separately and ignored by Git. Run:

```powershell
.\.venv\Scripts\python.exe -m scripts.download_hand_model
```

The installer uses Google's versioned MediaPipe Hand Landmarker float16 bundle,
version 1, containing palm detection and hand landmark models:

- [Official model download](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task)
- SHA-256: `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1`
- [MediaPipe Hand Landmarker documentation and model references](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker)

The installer verifies the bytes before installation and reuses a verified
existing model without network access. It rejects an existing file with a
different digest so a custom model is not overwritten. Model updates require
reviewing and changing both the versioned URL and digest. Consult the upstream
model card and terms before redistributing model assets.
