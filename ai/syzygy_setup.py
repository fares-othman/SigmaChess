"""Run python -m ai.syzygy_setup DIRECTORY to cache 3–5 piece WDL and DTZ files."""

from pathlib import Path
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
import argparse, re, chess


def install(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    jobs = []
    for kind in ("wdl", "dtz"):
        base = f"https://tablebase.lichess.ovh/tables/standard/3-4-5-{kind}/"
        with urlopen(base, timeout=30) as response:
            index = response.read().decode()
        for name, size in re.findall(
            r'href="([KQRBNPv]+\.rtb[wz])".*?\s(\d+)\s*$', index, re.M
        ):
            jobs.append((base, name, int(size)))
    if len(set(name for _, name, _ in jobs)) != 290:
        raise ValueError("Incomplete Syzygy index")

    def fetch(job):
        base, name, size = job
        magic = chess.Board.tbw_magic if name.endswith("w") else chess.Board.tbz_magic
        dest = folder / name
        if dest.exists() and dest.stat().st_size == size:
            with dest.open("rb") as f:
                if f.read(4) == magic:
                    return
        with urlopen(base + name, timeout=90) as response:
            data = response.read(size + 1)
        if len(data) != size or not data.startswith(magic):
            raise ValueError(name)
        tmp = folder / (name + ".part")
        tmp.write_bytes(data)
        tmp.replace(dest)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, jobs))
    return len(jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder")
    print(install(parser.parse_args().folder))
