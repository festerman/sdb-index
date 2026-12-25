Setup to index death records from (initially) Tärna parish in Västmanland county, 1750-1800.

Google Gemini suggested Kraken, plus the Swedish Lion HTR models, running in a uv environment.

## Kraken environment

The installed environment uses `uv`, Python 3.13.18, Kraken 7.3 and PyTorch
2.14.0. The original setup commands were not present in the saved terminal
history; the following recreates the Kraken environment based on those
installed versions. Run it from the project directory when creating a new
environment (do not recreate an existing `.venv`):

```sh
uv venv --python 3.13.18 --prompt sdb-index .venv
uv pip install --python .venv/bin/python 'kraken==7.3' 'torch==2.14.0'
```

Activate the existing Kraken environment in each new Bash terminal:

```sh
source .venv/bin/activate
```

The prompt becomes `(sdb-index)` and `python` and `kraken` use this environment.
Run `deactivate` to leave it. This is separate from the IIIF downloader's
`iiif_download/.venv`.

The recognition model is stored at
`.models/swedish-lion-kraken-ppocrv6-medium-handwritten.safetensors`; installing
Kraken does not download that model. To segment and transcribe an image:

```sh
mkdir -p text
kraken -r -d cpu \
  -i images/C0020717_00011.jpg text/C0020717_00011.txt \
  segment -bl ocr \
  -m .models/swedish-lion-kraken-ppocrv6-medium-handwritten.safetensors -B 32
```

CPU processing was verified successfully. The installed PyTorch build includes
CUDA support, but no CUDA device was available in this environment:
`torch.cuda.is_available()` returned `False`. Use `-d cuda:0` only when a
compatible GPU and driver are available. The `-r` flag exposes the underlying
exception instead of only reporting that processing failed.

## IIIF downloader environment

The official Riksarkivet IIIF downloader is installed in `iiif_download/`.
Recreate its isolated environment with:

```sh
uv venv iiif_download/.venv
uv pip install --python iiif_download/.venv/bin/python -r iiif_download/requirements.txt
```

Run `iiif_download/.venv/bin/python iiif_download/download.py <pid>` to download
all available images for a collection into a ZIP in the current directory.

## Downloading images from Tärna E I:1

The [volume viewer](https://sok.riksarkivet.se/bildvisning/C0020717_00010)
offers downloads one image at a time. To download images 11 through 20 at full
resolution into `images/`, run:

```sh
./download-images.sh C0020717 11 20
```

Arguments are the bildid leader, start number and optional inclusive end number.
For a single image, omit the end number:

```sh
./download-images.sh C0020717 11
```

Image numbers correspond to the viewer's “Bild” numbers. Existing files are
skipped; downloads are saved in `images/` under the current directory.

The viewer sends a `Referer` header identifying `sok.riksarkivet.se`. In tests,
the IIIF manifest and images returned HTTP 403 without that header and HTTP 200
with it, including from `curl`; an authenticated browser session was not
required in those tests. Other browsers can work too: the inline browser is
not special. The unmodified Riksarkivet script sends no `Referer`, downloads
whole collections rather than ranges, and the collection for this volume
currently returns no manifest references. Its empty result is not proof that
the volume has no images.
