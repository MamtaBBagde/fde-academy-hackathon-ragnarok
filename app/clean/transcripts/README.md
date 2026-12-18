# Clean transcripts of scanned, photographed and image-only files

Each file here is the verified text of one file in `data/documents/` that has no usable text layer
(scans, a photographed handwritten note, a chat screenshot, an image-only table and a fax).
The name is the file's path under `data/documents/`, with `/` written as `__`, plus `.txt`.

Ingestion (`app/ingest.py`) uses a transcript in place of OCR and the vision model when one exists,
so the deployed service reads these files the same way every time without calling OCR or a vision model.
The originals in `data/` are not changed. Illegible content is marked `[UNREADABLE ...]`, never guessed.
To add audio, put the Whisper transcript here under the same naming rule, e.g.
`19_Helpline_Recordings__helpline_recording_0412.wav.txt`.
