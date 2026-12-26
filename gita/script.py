"""Write Sanskrit in Telugu letters (the two Unicode blocks run in parallel)."""
import re

_NASAL = [("ङ्", "क-घ"), ("ञ्", "च-झ"), ("ण्", "ट-ढ"), ("न्", "त-ध"), ("म्", "प-भ")]


def to_telugu(text):
    for nasal, group in _NASAL:  # Telugu writes these joined nasals as a sunna (ం)
        text = re.sub(nasal + f"(?=[{group}])", "ं", text)
    return "".join(
        chr(ord(c) + 0x300) if 0x0901 <= ord(c) <= 0x0963 else c for c in text
    )
