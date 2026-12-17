"use strict";

const byId = (id) => document.getElementById(id);
const elements = {
  body: document.body,
  copyCss: byId("copy-css"),
  cssDialog: byId("css-dialog"),
  cssOutput: byId("css-output"),
  desktopPreview: byId("desktop-preview"),
  dialogCopy: byId("dialog-copy"),
  dialogMessage: byId("dialog-message"),
  dropArea: byId("drop-area"),
  exportMenu: byId("export-menu"),
  exportToggle: byId("export-toggle"),
  imageInput: byId("image-input"),
  lightMode: byId("light-mode"),
  mobilePreview: byId("mobile-preview"),
  paletteCount: byId("palette-count"),
  paletteStatus: byId("palette-status"),
  paletteStrip: byId("palette-strip"),
  portfolioFrame: byId("portfolio-frame"),
  processingSummary: byId("processing-summary"),
  regenerate: byId("regenerate"),
  reset: byId("reset"),
  sourceImage: byId("source-image"),
  sourceName: byId("source-name"),
  swatchList: byId("swatch-list"),
  darkMode: byId("dark-mode"),
  contrastReadout: byId("contrast-readout"),
  toast: byId("toast"),
  viewCss: byId("view-css"),
};

const state = {
  sampleId: "ember-ridge",
  sourceName: "Ember Ridge",
  upload: null,
  result: null,
  mode: "light",
  requestController: null,
  objectUrl: null,
  toastTimer: null,
};

function showToast(message, kind = "info") {
  elements.toast.textContent = message;
  elements.toast.dataset.kind = kind;
  elements.toast.classList.add("is-visible");
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => {
    elements.toast.classList.remove("is-visible");
  }, 2800);
}

function setBusy(isBusy) {
  elements.dropArea.setAttribute("aria-busy", String(isBusy));
  elements.paletteStatus.dataset.state = isBusy ? "loading" : "";
  elements.paletteStatus.textContent = isBusy ? "Finding the colors…" : "";
  elements.regenerate.disabled = isBusy || !state.result;
  elements.paletteCount.disabled = isBusy;
}

function formatRgb(rgb) {
  return `rgb(${rgb.join(", ")})`;
}

function themeVariables(theme) {
  return Object.entries(theme)
    .map(([name, value]) => `--theme-${name.replaceAll("_", "-")}: ${value};`)
    .join("\n");
}

function buildCss() {
  if (!state.result) return "";
  const theme = state.result.themes[state.mode];
  const variables = themeVariables(theme);
  const palette = state.result.palette
    .map((color, index) => `  --palette-${index + 1}: ${color.hex};`)
    .join("\n");
  return `/* PalettePilot · ${state.mode} theme */\n:root {\n${variables}\n${palette}\n}\n`;
}

function setPortfolioTheme() {
  if (!state.result) return;
  const theme = state.result.themes[state.mode];
  const frame = elements.portfolioFrame;
  for (const [name, value] of Object.entries(theme)) {
    frame.style.setProperty(`--theme-${name.replaceAll("_", "-")}`, value);
  }
  elements.body.dataset.mode = state.mode;
  elements.lightMode.setAttribute("aria-pressed", String(state.mode === "light"));
  elements.darkMode.setAttribute("aria-pressed", String(state.mode === "dark"));
  renderArtwork(state.result.palette);
  renderContrast();
  elements.cssOutput.value = buildCss();
}

function renderArtwork(palette) {
  const artwork = byId("palette-artwork");
  const variables = ["--art-a", "--art-b", "--art-c", "--art-d"];
  variables.forEach((name, index) => {
    const color = palette[index % palette.length]?.hex || "#3F56C6";
    artwork.style.setProperty(name, color);
  });
  artwork.style.setProperty("--art-shadow", state.result.themes[state.mode].text);
}

function renderContrast() {
  const results = state.result.contrast[state.mode];
  const minimum = results.minimum_text;
  const passed = minimum >= 4.5;
  elements.contrastReadout.dataset.state = passed ? "pass" : "fail";
  elements.contrastReadout.innerHTML = `
    <span class="contrast-mark" aria-hidden="true">${passed ? "✓" : "!"}</span>
    <span>Text contrast · ${minimum.toFixed(2)}:1 minimum${passed ? " · WCAG AA" : " · needs review"}</span>
  `;
  elements.contrastReadout.title = [
    `Text/background ${results.text_background.toFixed(2)}:1`,
    `Muted/background ${results.muted_background.toFixed(2)}:1`,
    `Text/surface ${results.text_surface.toFixed(2)}:1`,
    `Text/accent ${results.on_accent_accent.toFixed(2)}:1`,
  ].join(" · ");
}

function renderPalette() {
  const palette = state.result.palette;
  elements.paletteStrip.replaceChildren();
  elements.swatchList.replaceChildren();
  for (const color of palette) {
    const segment = document.createElement("span");
    segment.style.backgroundColor = color.hex;
    segment.style.flex = String(color.count);
    segment.setAttribute("aria-hidden", "true");
    elements.paletteStrip.append(segment);

    const button = document.createElement("button");
    button.className = "swatch-row";
    button.type = "button";
    button.title = `Copy ${color.hex} · ${formatRgb(color.rgb)}`;
    button.setAttribute("aria-label", `Copy ${color.hex}, ${formatRgb(color.rgb)}, ${color.percentage.toFixed(2)} percent`);

    const chip = document.createElement("span");
    chip.className = "swatch-chip";
    chip.style.backgroundColor = color.hex;
    chip.setAttribute("aria-hidden", "true");
    const value = document.createElement("span");
    value.className = "swatch-value";
    value.textContent = color.hex;
    const rgb = document.createElement("span");
    rgb.className = "swatch-rgb";
    rgb.textContent = formatRgb(color.rgb);
    const labels = document.createElement("span");
    labels.append(value, rgb);
    const percentage = document.createElement("span");
    percentage.className = "swatch-percent";
    percentage.textContent = `${color.percentage.toFixed(1)}%`;
    const copyIcon = document.createElement("span");
    copyIcon.className = "swatch-copy";
    copyIcon.textContent = "⧉";
    copyIcon.setAttribute("aria-hidden", "true");
    button.append(chip, labels, percentage, copyIcon);
    button.addEventListener("click", () => copyText(color.hex, `${color.hex} copied`));
    elements.swatchList.append(button);
  }
}

function updateResult(result) {
  state.result = result;
  elements.paletteStatus.dataset.state = "success";
  elements.paletteStatus.textContent = result.effective_count < result.requested_count
    ? `${result.effective_count} distinct colors found from ${result.requested_count} requested.`
    : `${result.effective_count} colors extracted.`;
  elements.processingSummary.textContent =
    `${result.sampled_pixels.toLocaleString()} pixels · ${result.metrics.processing_ms.toFixed(1)} ms`;
  elements.regenerate.disabled = false;
  elements.copyCss.disabled = false;
  elements.exportToggle.disabled = false;
  elements.viewCss.disabled = false;
  renderPalette();
  setPortfolioTheme();
}

async function analyze() {
  if (state.requestController) state.requestController.abort();
  const controller = new AbortController();
  state.requestController = controller;
  setBusy(true);
  const form = new FormData();
  form.set("k", elements.paletteCount.value);
  if (state.upload) {
    form.set("image", state.upload, state.upload.name);
  } else {
    form.set("sample_id", state.sampleId);
  }

  try {
    const response = await fetch("/api/palette", {
      method: "POST",
      body: form,
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || "The palette could not be created.");
    if (controller.signal.aborted) return;
    updateResult(payload);
  } catch (error) {
    if (error.name === "AbortError") return;
    elements.paletteStatus.dataset.state = "error";
    elements.paletteStatus.textContent = error.message || "The image could not be analyzed.";
    showToast(elements.paletteStatus.textContent, "error");
  } finally {
    if (state.requestController === controller) {
      state.requestController = null;
      elements.regenerate.disabled = !state.result;
      elements.paletteCount.disabled = false;
      elements.dropArea.setAttribute("aria-busy", "false");
    }
  }
}

function setSelectedSample(id) {
  state.sampleId = id;
  state.upload = null;
  if (state.objectUrl) {
    URL.revokeObjectURL(state.objectUrl);
    state.objectUrl = null;
  }
  const button = document.querySelector(`[data-sample="${CSS.escape(id)}"]`);
  if (!button) return;
  state.sourceName = button.querySelector("span").textContent;
  elements.sourceImage.src = button.querySelector("img").src;
  elements.sourceImage.alt = `${state.sourceName} sample image`;
  elements.sourceName.textContent = state.sourceName;
  document.querySelectorAll(".sample-button").forEach((item) => {
    const selected = item === button;
    item.classList.toggle("is-selected", selected);
    item.setAttribute("aria-pressed", String(selected));
  });
  void analyze();
}

function setUpload(file) {
  if (!file) return;
  const supported = ["image/jpeg", "image/png", "image/webp"].includes(file.type);
  if (!supported) {
    showToast("Choose a JPG, PNG or WebP image.", "error");
    return;
  }
  if (file.size > 10 * 1024 * 1024) {
    showToast("Choose an image under 10 MB.", "error");
    return;
  }
  state.upload = file;
  state.sampleId = null;
  state.sourceName = file.name;
  if (state.objectUrl) URL.revokeObjectURL(state.objectUrl);
  state.objectUrl = URL.createObjectURL(file);
  elements.sourceImage.src = state.objectUrl;
  elements.sourceImage.alt = `Uploaded image preview: ${file.name}`;
  elements.sourceName.textContent = file.name;
  document.querySelectorAll(".sample-button").forEach((button) => {
    button.classList.remove("is-selected");
    button.setAttribute("aria-pressed", "false");
  });
  void analyze();
}

async function copyText(text, successMessage) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(successMessage);
  } catch {
    elements.cssOutput.value = text;
    const isCss = successMessage.toLowerCase().includes("css");
    byId("dialog-title").textContent = isCss ? "Copy CSS manually" : "Copy color manually";
    byId("dialog-copy-help").textContent = "Clipboard access is unavailable here. Select the text and copy it manually.";
    elements.dialogMessage.textContent = "Select the text and copy it manually.";
    if (!elements.cssDialog.open) elements.cssDialog.showModal();
    elements.cssOutput.focus();
    elements.cssOutput.select();
  }
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

function exportJson() {
  const output = {
    source: state.result.source,
    requested_count: state.result.requested_count,
    effective_count: state.result.effective_count,
    sampled_pixels: state.result.sampled_pixels,
    palette: state.result.palette,
    themes: state.result.themes,
    contrast: state.result.contrast,
    metrics: state.result.metrics,
  };
  downloadBlob(
    new Blob([JSON.stringify(output, null, 2)], { type: "application/json" }),
    "palettepilot-palette.json",
  );
}

function exportPng() {
  const palette = state.result.palette;
  const canvas = document.createElement("canvas");
  canvas.width = 1600;
  canvas.height = 680;
  const context = canvas.getContext("2d");
  if (!context) {
    showToast("Your browser could not create the PNG.", "error");
    return;
  }
  context.fillStyle = "#F3F4EF";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = "#18262A";
  context.font = "600 42px 'Segoe UI', sans-serif";
  context.fillText("PalettePilot", 70, 96);
  context.fillStyle = "#687579";
  context.font = "22px 'Segoe UI', sans-serif";
  context.fillText(`${state.result.source.name} · ${palette.length} colors`, 70, 137);
  const left = 70;
  const top = 190;
  const gap = 14;
  const cardWidth = (canvas.width - left * 2 - gap * (palette.length - 1)) / palette.length;
  for (const [index, color] of palette.entries()) {
    const x = left + index * (cardWidth + gap);
    context.fillStyle = color.hex;
    context.beginPath();
    context.roundRect(x, top, cardWidth, 330, 18);
    context.fill();
    context.fillStyle = "#18262A";
    context.font = "600 23px ui-monospace, monospace";
    context.fillText(color.hex, x, top + 378);
    context.font = "18px 'Segoe UI', sans-serif";
    context.fillStyle = "#687579";
    context.fillText(`${color.percentage.toFixed(1)}%`, x, top + 414);
    context.fillText(formatRgb(color.rgb), x, top + 445);
  }
  canvas.toBlob((blob) => {
    if (blob) downloadBlob(blob, "palettepilot-swatches.png");
    else showToast("Your browser could not create the PNG.", "error");
  }, "image/png");
}

function openCssDialog() {
  byId("dialog-title").textContent = "Theme CSS";
  byId("dialog-copy-help").textContent =
    "These theme tokens are tuned for contrast. The extracted palette above keeps the image’s original colors.";
  elements.cssOutput.value = buildCss();
  elements.dialogMessage.textContent = "";
  elements.cssDialog.showModal();
  elements.cssOutput.focus();
  elements.cssOutput.select();
}

function closeExportMenu() {
  elements.exportMenu.hidden = true;
  elements.exportToggle.setAttribute("aria-expanded", "false");
}

function resetStudio() {
  elements.paletteCount.value = "5";
  state.mode = "light";
  elements.portfolioFrame.classList.remove("is-mobile");
  elements.desktopPreview.setAttribute("aria-pressed", "true");
  elements.mobilePreview.setAttribute("aria-pressed", "false");
  setSelectedSample("ember-ridge");
}

byId("upload-button").addEventListener("click", () => elements.imageInput.click());
elements.dropArea.addEventListener("click", () => elements.imageInput.click());
elements.dropArea.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    elements.imageInput.click();
  }
});
elements.imageInput.addEventListener("change", (event) => {
  setUpload(event.target.files?.[0]);
  event.target.value = "";
});
for (const eventName of ["dragenter", "dragover"]) {
  elements.dropArea.addEventListener(eventName, (event) => {
    event.preventDefault();
    elements.dropArea.classList.add("is-dragging");
  });
}
for (const eventName of ["dragleave", "drop"]) {
  elements.dropArea.addEventListener(eventName, (event) => {
    event.preventDefault();
    elements.dropArea.classList.remove("is-dragging");
  });
}
elements.dropArea.addEventListener("drop", (event) => setUpload(event.dataTransfer?.files?.[0]));
document.querySelectorAll(".sample-button").forEach((button) => {
  button.addEventListener("click", () => setSelectedSample(button.dataset.sample));
});
elements.paletteCount.addEventListener("change", () => void analyze());
elements.regenerate.addEventListener("click", () => void analyze());
elements.reset.addEventListener("click", resetStudio);
elements.lightMode.addEventListener("click", () => {
  state.mode = "light";
  setPortfolioTheme();
});
elements.darkMode.addEventListener("click", () => {
  state.mode = "dark";
  setPortfolioTheme();
});
elements.desktopPreview.addEventListener("click", () => {
  elements.portfolioFrame.classList.remove("is-mobile");
  elements.desktopPreview.setAttribute("aria-pressed", "true");
  elements.mobilePreview.setAttribute("aria-pressed", "false");
});
elements.mobilePreview.addEventListener("click", () => {
  elements.portfolioFrame.classList.add("is-mobile");
  elements.mobilePreview.setAttribute("aria-pressed", "true");
  elements.desktopPreview.setAttribute("aria-pressed", "false");
});
elements.copyCss.addEventListener("click", () => copyText(buildCss(), "Theme CSS copied"));
elements.viewCss.addEventListener("click", openCssDialog);
elements.dialogCopy.addEventListener("click", () => copyText(buildCss(), "Theme CSS copied"));
elements.exportToggle.addEventListener("click", () => {
  const isOpen = elements.exportMenu.hidden;
  elements.exportMenu.hidden = !isOpen;
  elements.exportToggle.setAttribute("aria-expanded", String(isOpen));
});
document.addEventListener("click", (event) => {
  if (!event.target.closest(".export-wrap")) closeExportMenu();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeExportMenu();
});
elements.exportMenu.querySelectorAll("[data-export]").forEach((button) => {
  button.addEventListener("click", () => {
    const type = button.dataset.export;
    if (type === "css") downloadBlob(new Blob([buildCss()], { type: "text/css" }), "palettepilot-theme.css");
    if (type === "json") exportJson();
    if (type === "png") exportPng();
    closeExportMenu();
  });
});

setSelectedSample("ember-ridge");
