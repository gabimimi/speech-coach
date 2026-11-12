"""Standalone Whisper transcription worker (runs in its own uv environment, see stt.py).

    uv run --python 3.12 --no-project --with faster-whisper --with av==15.0.0 whisper_worker.py <audio> [model]

Prints JSON: {"text": ..., "words": [{"word": ..., "start_s": ..., "end_s": ...}]}

Why a separate process: faster-whisper's native wheels lag new Python releases; the main project is
on 3.14. Why Whisper at all: the dialog-optimized live transcript collapses hesitations, and we want
every "um" counted. The initial_prompt nudges Whisper to keep disfluencies instead of cleaning them.
"""

import json
import sys


def main() -> None:
    path = sys.argv[1]
    model_name = sys.argv[2] if len(sys.argv) > 2 else "small.en"

    from faster_whisper import WhisperModel

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(
        path,
        language="en",
        word_timestamps=True,
        vad_filter=False,  # VAD would strip exactly the hesitations we want to count
        condition_on_previous_text=False,
        initial_prompt="Um, uh, so, like, you know, I mean... Umm, hmm, uh, let me think. So, um, yeah.",
    )
    words = []
    texts = []
    for seg in segments:
        texts.append(seg.text.strip())
        for w in seg.words or []:
            words.append({"word": w.word.strip(), "start_s": round(w.start, 2), "end_s": round(w.end, 2)})
    print(json.dumps({"text": " ".join(texts), "words": words}))


if __name__ == "__main__":
    main()
