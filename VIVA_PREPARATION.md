# PalettePilot VIVA Preparation

## Short project explanation

PalettePilot is a local web application that analyzes an image and creates a
usable website color theme. A Flask backend uses Scikit-learn K-Means to group
sampled RGB pixels. The interface shows the original extracted palette
separately from contrast-adjusted light and dark theme tokens, then previews
them on a responsive portfolio and exports CSS, JSON, or PNG.

## Likely questions

### Why did you choose K-Means?

The image has no predefined color labels. K-Means is an unsupervised method
that groups similar RGB pixel values into a chosen number of clusters. Each
cluster center represents a palette color, and the number of assigned pixels
provides its proportion.

### What is the input to the model?

The input is a two-dimensional array with one row per sampled visible pixel
and three columns for red, green, and blue values. The application resizes an
image to a maximum side of 320 pixels before clustering to bound memory and
processing work.

### Why is the result reproducible?

The model uses a fixed random state (`42`), a fixed `n_init` value (`10`), a
fixed iteration limit, deterministic image resizing, and deterministic pixel
sampling. The same image and palette size should produce the same cluster
colors and proportions; processing time can vary between runs.

### What does `k` mean?

`k` is the requested number of clusters, selected from 3 to 8. If an image
contains fewer distinct colors than requested, the application reports the
smaller effective number instead of repeating colors.

### How are palette percentages calculated?

The backend counts how many analyzed pixels are assigned to each cluster and
divides each count by the total number of visible sampled pixels. The rounded
percentages are apportioned so they sum to 100%.

### What is inertia?

Inertia is the sum of squared Euclidean distances between each pixel and its
assigned cluster center. Lower inertia means pixels are, on average, closer to
their centers, but inertia generally decreases as the number of clusters grows.
It should be compared alongside other measures and the intended palette size.

### What is the silhouette score?

The silhouette score compares how close a point is to its own cluster with
how close it is to another cluster. It is defined only when at least two
clusters exist and not every point is its own cluster. PalettePilot calculates
it on a deterministic sample of the dataset and omits it when those conditions
are not met.

### What does RGB reconstruction RMSE mean?

It is the root mean square difference across the three RGB channels between a
sampled pixel and its assigned rounded cluster center. It is a color
approximation measure on a 0–255 scale, not a classification accuracy score.

### Why does the application use Flask?

Flask provides a small local HTTP server for the page and the image-analysis
endpoint. It keeps the example understandable while separating browser
presentation from the Python machine-learning implementation.

### Are uploaded images stored?

No. The Flask route reads the upload into memory, validates it, analyzes its
pixels, and returns the result. The application does not write uploads to disk
or include them in the sample dataset.

### How are light and dark themes made accessible?

The extracted palette remains unchanged. Theme colors are stored separately.
The backend calculates relative luminance and contrast ratios, then adjusts
theme foreground colors until the displayed text pairs meet at least 4.5:1.
The application shows the measured minimum rather than assuming a palette is
accessible.

### What are the main limitations?

RGB distance is not perceptually uniform, resizing can miss small details, and
K-Means does not understand objects or image meaning. The three bundled images
make a reproducible demonstration dataset but do not represent every kind of
image. The report's clustering measures describe color grouping, not semantic
accuracy.

### How can the project be run?

Create a local virtual environment, install `requirements.txt`, run
`python app.py`, and open `http://127.0.0.1:5050/`. The project has no cloud
inference or external runtime dependency after installation.
