"""Fetch the author CLAMP checkpoint and PubChem18 metadata via HTTP ranges."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import os
import re
import time
from urllib.request import Request, urlopen
import zipfile


OUT = Path(os.environ["T020_RUN"]) / "upstream" / "clamp-assets"
CHECKPOINT = "https://cloud.ml.jku.at/public.php/dav/files/7nxgpAQrTr69Rp2"
PUBCHEM18 = "https://cloud.ml.jku.at/public.php/dav/files/2ybfLRXWSYb4DZN"
HP = "https://cloud.ml.jku.at/public.php/dav/files/dRX9TWPrF7WqnHd"
CHUNK = 4 * 1024 * 1024


def fetch(url, start, stop):
    request = Request(url, headers={"Range": f"bytes={start}-{stop - 1}"})
    for attempt in range(4):
        try:
            with urlopen(request, timeout=25) as response:
                pattern = rf"bytes {start}-{stop - 1}/(\d+)"
                if response.status != 206 or re.fullmatch(pattern, response.headers["Content-Range"]) is None:
                    raise ValueError("Unexpected range response")
                data = response.read()
                if len(data) != stop - start:
                    raise ValueError("Truncated range")
                return data
        except (OSError, ValueError) as exc:
            if attempt == 3:
                raise
            print("retry", start, stop, str(exc), flush=True)
            time.sleep(1 + attempt)


def parallel(url, size, output, ranges, workers=12):
    """Write only specified ranges into a sparse file before atomic publication."""
    partial = output.with_suffix(output.suffix + ".ranges")
    partial.touch(exist_ok=True)
    with partial.open("r+b") as f, ThreadPoolExecutor(workers) as pool:
        f.truncate(size)
        def download(pair):
            start, stop = pair
            return start, fetch(url, start, stop)
        for i, (start, data) in enumerate(pool.map(download, ranges), 1):
            f.seek(start)
            f.write(data)
            if i % 8 == 0 or i == len(ranges):
                print(output.name, i, len(ranges), flush=True)
    return partial


def checkpoint():
    out = OUT / "verified"
    out.mkdir(exist_ok=True)
    size = 667072057
    weights = out / "checkpoint.pt"
    parts = [(i, min(i + CHUNK, size)) for i in range(0, size, CHUNK)]
    partial = parallel(CHECKPOINT, size, weights, parts)
    with zipfile.ZipFile(partial) as full:
        bad = full.testzip()
        if bad is not None:
            raise ValueError(f"Checkpoint archive CRC failed: {bad}")
    partial.replace(weights)
    with urlopen(HP, timeout=20) as r:
        hp = r.read()
    (out / "hp.json").write_bytes(hp)


def pubchem_metadata():
    size = 1628876067
    out = OUT / "pubchem18-metadata"
    out.mkdir(exist_ok=True)
    archive = out / "pubchem18-metadata.zip"
    tail = (size - 65536, size)
    # Central directory offsets describe the original ZIP, even for a sparse copy.
    partial = parallel(PUBCHEM18, size, archive, [tail], workers=1)
    with zipfile.ZipFile(partial) as z:
        directory = sorted(z.infolist(), key=lambda entry: entry.header_offset)
    ranges = [tail]
    metadata_names = {"assay_names.parquet", "compound_names.parquet", "compound_smiles.parquet"}
    for i, member in enumerate(directory):
        if Path(member.filename).name not in metadata_names:
            continue
        start = member.header_offset
        stop = directory[i + 1].header_offset if i + 1 < len(directory) else tail[0]
        ranges.extend((j, min(j + CHUNK, stop)) for j in range(start, stop, CHUNK))
    partial = parallel(PUBCHEM18, size, archive, ranges)
    with zipfile.ZipFile(partial) as z:
        for name in z.namelist():
            if Path(name).name in metadata_names:
                (out / Path(name).name).write_bytes(z.read(name))
    print("PubChem18 metadata extracted and CRC verified", flush=True)


if __name__ == "__main__":
    import sys
    {"checkpoint": checkpoint, "metadata": pubchem_metadata}[sys.argv[1]]()
