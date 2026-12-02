(function () {
  const form = document.querySelector("[data-site-appearance-form]");
  if (!form) return;

  const isHex = (value) => /^#[0-9a-f]{6}$/i.test(value || "");
  const fieldValue = (name) => {
    const field = form.elements.namedItem(name);
    return field && isHex(field.value) ? field.value : null;
  };
  const luminance = (color) => {
    const channels = [1, 3, 5].map((index) => parseInt(color.slice(index, index + 2), 16) / 255);
    const linear = channels.map((value) => value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
  };
  const contrastRatio = (foreground, background) => {
    const values = [luminance(foreground), luminance(background)].sort((a, b) => b - a);
    return (values[0] + 0.05) / (values[1] + 0.05);
  };
  const contrastText = (background) => {
    const light = "#ffffff";
    const dark = "#14181f";
    return contrastRatio(light, background) > contrastRatio(dark, background) ? light : dark;
  };

  function updatePreview(preview) {
    const scheme = preview.dataset.appearancePreview;
    const prefix = scheme + "_";
    const primary = fieldValue("primary_color");
    const accent = fieldValue("accent_color");
    const background = fieldValue(prefix + "background_color");
    const surface = fieldValue(prefix + "surface_color");
    const section = fieldValue(prefix + "surface_alt_color");
    const text = fieldValue(prefix + "text_color");
    const muted = fieldValue(prefix + "muted_color");
    const border = fieldValue(prefix + "border_color");
    if (![primary, accent, background, surface, section, text, muted, border].every(Boolean)) return;

    preview.style.setProperty("--palette-primary", primary);
    preview.style.setProperty("--palette-accent", accent);
    preview.style.setProperty("--palette-on-primary", contrastText(primary));
    preview.style.setProperty("--palette-on-accent", contrastText(accent));
    preview.style.setProperty("--palette-background", background);
    preview.style.setProperty("--palette-surface", surface);
    preview.style.setProperty("--palette-section", section);
    preview.style.setProperty("--palette-text", text);
    preview.style.setProperty("--palette-muted", muted);
    preview.style.setProperty("--palette-border", border);

    const ratios = [background, surface].map((color) => Math.min(
      contrastRatio(text, color),
      contrastRatio(muted, color),
    ));
    const minimum = Math.min(...ratios);
    const status = preview.querySelector("[data-contrast-message]");
    status.classList.toggle("is-good", minimum >= 4.5);
    status.classList.toggle("is-low", minimum < 4.5);
    status.textContent = minimum >= 4.5
      ? `تباين النص جيد (${minimum.toFixed(1)}:1)`
      : `التباين منخفض (${minimum.toFixed(1)}:1)؛ المطلوب 4.5:1 على الأقل`;

    const value = preview.querySelector(".appearance-preview-eyebrow");
    value.style.color = scheme === "dark"
      ? `color-mix(in srgb, ${accent} 80%, #fff)`
      : `color-mix(in srgb, ${accent} 55%, #000)`;
  }

  function updateValues() {
    form.querySelectorAll("[data-color-field]").forEach((field) => {
      const output = form.querySelector(`[data-color-value="${field.name}"]`);
      if (output) output.value = field.value.toUpperCase();
    });
    document.querySelectorAll("[data-appearance-preview]").forEach(updatePreview);
  }

  form.querySelectorAll("[data-color-field]").forEach((field) => {
    field.addEventListener("input", updateValues);
    field.addEventListener("change", updateValues);
  });
  const resetButton = form.querySelector("[data-reset-appearance]");
  if (resetButton) {
    resetButton.addEventListener("click", (event) => {
      if (!window.confirm(resetButton.dataset.confirm)) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    });
  }
  updateValues();
})();
