#!/usr/bin/env python3
"""Coloca efeitos sonoros num Short já pronto, sem re-encodar o vídeo.

- "whoosh" em cada corte de cena (início de cada segmento, menos o primeiro)
- "pop" quando entra uma legenda com número (mesma divisão de make_short.py)

Uso: python3 tools/add_sfx.py videos/NNN-tema/projeto.json [saida.mp4] [--corte NOME]
Sem saída, substitui o video.mp4 do projeto. NOME é um .wav da pasta sfx/
(sem extensão) para os cortes, ou "nenhum" para só os pops.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

from make_short import WORDS_PER_CAPTION

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WHOOSH_PADRAO = "corda"  # escolhido pelo dono do canal
POP = os.path.join(ROOT, "sfx", "pop.wav")
WHOOSH_VOL = 0.35   # ~ -14 dB de pico, abaixo da voz
POP_VOL = 0.45
WHOOSH_LEAD = 0.25  # o whoosh começa um pouco antes do corte


def caption_starts_with_number(lines):
    times = []
    for ln in lines:
        words = ln["text"].split()
        chunks = [words[i:i + WORDS_PER_CAPTION] for i in range(0, len(words), WORDS_PER_CAPTION)]
        total = sum(len(" ".join(c)) for c in chunks) or 1
        t = ln["start"]
        for c in chunks:
            text = " ".join(c)
            if re.search(r"\d", text):
                times.append(t)
            t += ln["duration"] * len(text) / total
    return times


def main(spec_path, out=None, corte=WHOOSH_PADRAO):
    spec = json.load(open(spec_path, encoding="utf-8"))
    video = spec["output"]
    if not out and spec.get("sfx"):
        sys.exit(f"{video} já tem efeitos ({spec['sfx']}); refaça o vídeo com make_short.py e apague a chave \"sfx\" do projeto antes de aplicar de novo")
    out = out or video
    cuts = [] if corte == "nenhum" else [max(0.0, s["start"] - WHOOSH_LEAD) for s in spec["segments"][1:]]
    whoosh = os.path.join(ROOT, "sfx", corte + ".wav")
    pops = caption_starts_with_number(spec["lines"])

    inputs, chains, labels = [], [], []
    for i, t in enumerate(cuts):
        inputs += ["-i", whoosh]
        ms = int(t * 1000)
        chains.append(f"[{len(inputs)//2}:a]volume={WHOOSH_VOL},adelay={ms}|{ms}[w{i}]")
        labels.append(f"[w{i}]")
    for i, t in enumerate(pops):
        inputs += ["-i", POP]
        ms = int(t * 1000)
        chains.append(f"[{len(inputs)//2}:a]volume={POP_VOL},adelay={ms}|{ms}[p{i}]")
        labels.append(f"[p{i}]")

    n = len(labels) + 1
    fc = ";".join(chains + [f"[0:a]{''.join(labels)}amix=inputs={n}:duration=first:normalize=0,alimiter=limit=0.95[a]"])
    tmp = tempfile.NamedTemporaryFile(suffix=".mp4", dir=os.path.dirname(out), delete=False).name
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", video] + inputs + [
        "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", tmp]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        os.unlink(tmp)
        sys.exit(r.stderr[-3000:])
    os.replace(tmp, out)
    if out == video:
        spec["sfx"] = corte
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)
    print(f"{out}: {len(cuts)} whoosh, {len(pops)} pop")


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    args = sys.argv[1:]
    corte = WHOOSH_PADRAO
    if "--corte" in args:
        i = args.index("--corte")
        corte = args[i + 1]
        del args[i:i + 2]
    main(args[0], args[1] if len(args) > 1 else None, corte)
