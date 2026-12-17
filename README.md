# PalettePilot

PalettePilot turns an image into a practical website color theme. It extracts
dominant colors with a local Scikit-learn K-Means backend, checks generated
light and dark theme colors for contrast, and previews the result on a
personalized portfolio.

Prepared for **IBM SkillsBuild × BharatCares Winter Training Program 2026,
Submission 2** by **Kushal Gajjar**.

## What it does

- Accepts JPG, PNG, and WebP images, or one of three bundled illustrations.
- Extracts 3–8 dominant colors with deterministic K-Means clustering.
- Reports each original HEX/RGB color and its share of sampled visible pixels.
- Creates separate light and dark theme tokens and calculates WCAG contrast.
- Previews the palette on a personalized, responsive portfolio.
- Copies HEX values or CSS and downloads CSS, JSON, or a PNG swatch sheet.
- Processes uploads in memory. Uploaded files are not retained or added to the
  public sample dataset.

The browser handles presentation and exports. Image preprocessing and
clustering run in Python; client-side JavaScript does not implement a clustering
algorithm. No account, database, paid API, remote font, or cloud inference is
required.

## Run locally on Windows

Install Python 3.12 or newer, then open PowerShell in this project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:5050/](http://127.0.0.1:5050/). The server binds to
loopback only.

To restart later:

```powershell
Set-Location C:\Users\Kushal\Desktop\PalettePilot
.\.venv\Scripts\Activate.ps1
python app.py
```

Keep the terminal open while using the app. Press `Ctrl+C` there to stop it.

## Tests and reproducible evaluation

Run the automated tests:

```powershell
python -m unittest discover -s tests -v
```

Regenerate the CSV dataset from the three bundled images:

```powershell
python scripts\generate_dataset.py
```

Evaluate K-Means for palette sizes 3 through 8:

```powershell
python scripts\evaluate.py
```

The script reads `data\sample_pixels.csv` and writes measured results to
`data\evaluation_results.json`. It records inertia, silhouette score where
valid, RGB reconstruction RMSE, and model fit time. It does not report
classification accuracy: this is an unsupervised clustering task without
ground-truth color labels.

The dataset includes only pixels sampled at deterministic grid positions from
the bundled Ember Ridge, Lunar Bloom, and Tidal Cove PNGs. Each record contains
`image_id`, `x`, `y`, `r`, `g`, and `b`; coordinates use the oriented source
image with the top-left pixel at `(0, 0)`. User uploads are never read by the
dataset generator.

### Project report

The report builder requires evaluation results and actual screenshots of the
running application. Save desktop and mobile captures as
`screenshots\desktop.png` and `screenshots\mobile.png`, then run:

```powershell
python scripts\build_report.py
```

It creates `project_report.pdf`. It fails clearly if the measured results,
dataset, or screenshots are missing; it does not invent them.

## Project map

```text
app.py                         Flask routes and input validation
palette_engine.py              Image processing, K-Means, theme and contrast
templates\index.html           Application structure
static\css\app.css             Responsive visual system
static\js\app.js               UI state, rendering, copy and exports
static\samples\                 Three bundled prototype sample images
scripts\generate_dataset.py    Reproducible sample-pixel CSV
scripts\evaluate.py            Unsupervised clustering evaluation
scripts\build_report.py        PDF report from real results and screenshots
data\sample_pixels.csv         Generated bundled-image dataset
tests\test_app.py              API, image, ML and dataset tests
VIVA_PREPARATION.md            Project-specific discussion prompts
```

## Method and measures

Pillow applies EXIF orientation, bounds processing to a deterministic
320-pixel maximum side, and omits fully transparent pixels. Scikit-learn
`KMeans` uses `random_state=42`, `n_init=10`, and Lloyd's algorithm. Inertia is
recomputed from the fitted centers with a float64 sum and reported to one
decimal to avoid implying precision beyond numerical reduction stability. Pixel
assignment counts determine the proportions. If the image contains fewer
distinct colors than requested, the result reports the smaller effective
palette rather than inventing duplicate colors.

The app's `reconstruction_rmse` is the root mean square error across RGB
channels from 0 to 255, comparing each analyzed pixel with its assigned
rounded cluster center. Evaluation reports the same error on the generated
CSV. Silhouette is calculated only when at least two clusters are present and
uses deterministic random subsampling of up to 2,000 rows. Evaluation fit time
measures `fit_predict` and excludes silhouette computation.

Palette colors remain unchanged. Light and dark theme tokens are adjusted
separately to meet the reported contrast ratios. Standard text pairs are checked
against the WCAG AA 4.5:1 threshold.

## Limitations

K-Means measures Euclidean distance in RGB space, which is not perceptually
uniform. Resizing bounds processing time but can lose small image details.
Silhouette and reconstruction error describe cluster structure and color
approximation, not image meaning or semantic accuracy. The bundled dataset is
small and illustrative, not representative of all photography.

## Project files

[Project report](project_report.pdf) | [Pixel dataset](data/sample_pixels.csv) | [Evaluation](data/evaluation_results.json)
