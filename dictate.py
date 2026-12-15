"""Dictation done by Vosk where Apple's model is missing: `dictate.py <library> <model> <sample rate>` reads mono 16-bit
sound at that rate on its input, and writes one JSON line per event, as dictate.swift does."""
import ctypes
import json
import os
import sys


def tell(**fields):
    sys.stdout.buffer.write(json.dumps(fields).encode() + b"\n")
    sys.stdout.buffer.flush()


def main(library, model, rate):
    if os.name == "nt":
        os.add_dll_directory(os.path.dirname(library))  # The runtime it was built with sits beside it.
    vosk = ctypes.CDLL(library)
    for name, result, arguments in (
        ("vosk_set_log_level", None, [ctypes.c_int]),
        ("vosk_model_new", ctypes.c_void_p, [ctypes.c_char_p]),
        ("vosk_recognizer_new", ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_float]),
        ("vosk_recognizer_accept_waveform", ctypes.c_int, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]),
        ("vosk_recognizer_result", ctypes.c_char_p, [ctypes.c_void_p]),
        ("vosk_recognizer_partial_result", ctypes.c_char_p, [ctypes.c_void_p]),
        ("vosk_recognizer_final_result", ctypes.c_char_p, [ctypes.c_void_p]),
    ):
        function = getattr(vosk, name)
        function.restype, function.argtypes = result, arguments
    vosk.vosk_set_log_level(-1)
    # Vosk opens its files with narrow paths, which Windows reads in its own code page.
    loaded = vosk.vosk_model_new(model.encode("mbcs" if os.name == "nt" else sys.getfilesystemencoding()))
    if not loaded:
        return tell(error="The speech model did not load")
    recognizer = vosk.vosk_recognizer_new(loaded, float(rate))
    tell(state="listening")
    heard, rest = "", b""
    while data := sys.stdin.buffer.read1(1 << 14):
        data, rest = rest + data, b""
        if len(data) % 2:
            data, rest = data[:-1], data[-1:]
        if vosk.vosk_recognizer_accept_waveform(recognizer, data, len(data)) == 1:
            if words := json.loads(vosk.vosk_recognizer_result(recognizer))["text"]:
                tell(final=words)
            heard = ""
        elif (now := json.loads(vosk.vosk_recognizer_partial_result(recognizer))["partial"]) != heard:
            heard = now
            tell(heard=now)
    if words := json.loads(vosk.vosk_recognizer_final_result(recognizer))["text"]:
        tell(final=words)


if __name__ == "__main__":
    try:
        main(*sys.argv[1:4])
    except Exception as error:  # Such as a library this system lacks, which the page then names.
        tell(error=f"Dictation stopped: {error}")
        sys.exit(1)
