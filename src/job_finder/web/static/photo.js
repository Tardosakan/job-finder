// Me → CV → Photo: Edit picks a picture and opens the crop step (as Android's
// PhotoScreen/Crop.kt): drag and pinch it inside a round frame, then "Use photo" sends
// the part inside as a square JPEG (at most 800 px, ≤ 1 MB), base64 in JSON (POSTs must
// be JSON). Remove goes back to no photo. The page reloads to show the stored one.
"use strict";

// The crop view draws the picture to cover a square frame of `frame` CSS pixels (the
// short side fills it), times the pinch's `scale`, moved by the drag's `offset`.

/** How far the picture may move: the frame never shows anything outside it. */
const clampOffset = (w, h, frame, scale, offset) => {
  const k = Math.max(scale, 1);
  const short = Math.min(w, h);
  const maxX = (k * w * frame / short - frame) / 2;
  const maxY = (k * h * frame / short - frame) / 2;
  const clamp = (v, max) => Math.max(-max, Math.min(max, v));
  return { x: clamp(offset.x, maxX), y: clamp(offset.y, maxY) };
};

/** The square of the picture (its own pixels) inside the frame: {x, y, side}. */
const cropRect = (w, h, frame, scale, offset) => {
  const k = Math.max(scale, 1);
  const side = Math.min(w, h) / k;
  const moved = clampOffset(w, h, frame, k, offset);
  // A drag right shows more of the left: the centre moves the other way.
  const centreX = w / 2 - (moved.x * side) / frame;
  const centreY = h / 2 - (moved.y * side) / frame;
  return { x: centreX - side / 2, y: centreY - side / 2, side };
};

/** A picture's size shrunk to at most `max` on its long side (never grown). */
const fitSize = (w, h, max) => {
  const k = Math.min(1, max / Math.max(w, h));
  return { width: Math.round(w * k), height: Math.round(h * k) };
};

(() => {
  const PHOTO_SIZE = 800;
  const MAX_DECODED = 2048; // as Android: a 24 MP phone photo would be ~96 MB to keep
  const MAX_PHOTO_BYTES = 1_000_000;
  const MAX_ZOOM = 5;
  const DIM = "rgb(0 0 0 / 0.55)";
  const edit = document.querySelector("[data-photo-edit]");
  if (!edit) return;
  const input = document.querySelector("[data-photo-input]");
  const remove = document.querySelector("[data-photo-remove]");
  const message = document.querySelector("[data-photo-message]");
  const dialog = document.querySelector("dialog.photo-crop");
  const canvas = dialog.querySelector("[data-crop-canvas]");
  const use = dialog.querySelector("[data-crop-use]");
  const cancel = dialog.querySelector("[data-crop-cancel]");

  const post = async (url, body) => {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || jfText("save_failed", { status: response.status }));
    }
  };

  const showError = (error) => {
    message.textContent = error instanceof TypeError ? jfText("offline") : error.message;
  };

  // A data: URL; the part after the comma is the base64 file.
  const base64Of = (blob) =>
    new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1]);
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(blob);
    });

  // ---- The crop step --------------------------------------------------------------
  // `bitmap` is the picked picture at most MAX_DECODED px on its long side (a canvas).
  let bitmap = null;
  let busy = false; // the crop is being encoded or sent: Cancel waits
  let frameRequest = 0;
  let scale = 1;
  let offset = { x: 0, y: 0 };
  const pointers = new Map();

  const frame = () => canvas.clientWidth || 1;

  const paint = () => {
    frameRequest = 0;
    if (!bitmap) return;
    const size = frame();
    const ratio = window.devicePixelRatio || 1;
    const pixels = Math.round(size * ratio);
    // Setting the size reallocates the canvas: only when it changes.
    if (canvas.width !== pixels) {
      canvas.width = pixels;
      canvas.height = pixels;
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, size, size);
    const k = (size / Math.min(bitmap.width, bitmap.height)) * scale;
    const w = bitmap.width * k;
    const h = bitmap.height * k;
    ctx.drawImage(bitmap, (size - w) / 2 + offset.x, (size - h) / 2 + offset.y, w, h);
    // The dim outside the circle: the frame with the circle cut out (even-odd).
    ctx.beginPath();
    ctx.rect(0, 0, size, size);
    ctx.arc(size / 2, size / 2, size / 2, 0, Math.PI * 2);
    ctx.fillStyle = DIM;
    ctx.fill("evenodd");
  };

  // At most one paint per screen frame, however many pointer moves come in.
  const draw = () => {
    if (!frameRequest) frameRequest = requestAnimationFrame(paint);
  };

  const move = (dx, dy, zoom = 1) => {
    scale = Math.max(1, Math.min(MAX_ZOOM, scale * zoom));
    offset = clampOffset(bitmap.width, bitmap.height, frame(), scale, {
      x: offset.x + dx,
      y: offset.y + dy,
    });
    draw();
  };

  // One pointer drags; two pinch (their distance) and move (their midpoint).
  const middle = () => {
    const [a, b] = [...pointers.values()];
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) };
  };

  canvas.addEventListener("pointerdown", (event) => {
    canvas.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
  });
  canvas.addEventListener("pointermove", (event) => {
    if (!bitmap || !pointers.has(event.pointerId)) return;
    const before = pointers.size === 2 ? middle() : null;
    const last = pointers.get(event.pointerId);
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (before) {
      const after = middle();
      move(after.x - before.x, after.y - before.y, before.d ? after.d / before.d : 1);
    } else if (pointers.size === 1) {
      move(event.clientX - last.x, event.clientY - last.y);
    }
  });
  const lift = (event) => pointers.delete(event.pointerId);
  canvas.addEventListener("pointerup", lift);
  canvas.addEventListener("pointercancel", lift);
  canvas.addEventListener(
    "wheel",
    (event) => {
      if (!bitmap) return;
      event.preventDefault();
      move(0, 0, Math.exp(-event.deltaY / 500));
    },
    { passive: false },
  );

  dialog.addEventListener("close", () => {
    pointers.clear();
    bitmap = null;
  });
  // Escape asks to cancel; while the photo is being sent it can't be taken back.
  dialog.addEventListener("cancel", (event) => {
    if (busy) event.preventDefault();
  });
  cancel.addEventListener("click", () => dialog.close());

  // The part inside the frame as a JPEG, its quality stepped down until it fits.
  const croppedJpeg = async () => {
    const rect = cropRect(bitmap.width, bitmap.height, frame(), scale, offset);
    const out = Math.max(1, Math.min(Math.round(rect.side), PHOTO_SIZE));
    const output = document.createElement("canvas");
    output.width = out;
    output.height = out;
    output
      .getContext("2d")
      .drawImage(bitmap, rect.x, rect.y, rect.side, rect.side, 0, 0, out, out);
    // Whole tenths (9 → 3): 0.9 - 0.1 * 6 in floats is 0.30000000000000004, which
    // went one step too far, to 0.2.
    for (let tenths = 9; ; tenths -= 1) {
      const blob = await new Promise((resolve) =>
        output.toBlob(resolve, "image/jpeg", tenths / 10),
      );
      // null: the browser couldn't make the JPEG (e.g. out of memory), not the network.
      if (!blob) throw new Error(jfText("photo_unencodable"));
      if (blob.size <= MAX_PHOTO_BYTES || tenths <= 3) return blob;
    }
  };

  use.addEventListener("click", async () => {
    if (!bitmap) return;
    busy = true;
    use.disabled = true;
    cancel.disabled = true;
    try {
      const jpeg = await croppedJpeg();
      await post("/api/me/photo", { data: await base64Of(jpeg) });
      location.reload();
    } catch (error) {
      dialog.close();
      showError(error);
    } finally {
      busy = false;
      use.disabled = false;
      cancel.disabled = false;
    }
  });

  // The frame's size follows the screen (a turned phone, a resized window): paint again
  // at the new size, the picture kept inside the frame.
  new ResizeObserver(() => {
    if (bitmap && dialog.open) move(0, 0);
  }).observe(canvas);

  edit.addEventListener("click", () => input.click());

  // createImageBitmap turns the picture upright by its EXIF orientation.
  input.addEventListener("change", async () => {
    const file = input.files[0];
    input.value = "";
    if (!file) return;
    message.textContent = "";
    let picked;
    try {
      picked = await createImageBitmap(file);
    } catch {
      message.textContent = jfText("photo_unreadable");
      return;
    }
    const size = fitSize(picked.width, picked.height, MAX_DECODED);
    bitmap = document.createElement("canvas");
    bitmap.width = size.width;
    bitmap.height = size.height;
    bitmap.getContext("2d").drawImage(picked, 0, 0, size.width, size.height);
    picked.close();
    scale = 1;
    offset = { x: 0, y: 0 };
    dialog.showModal();
    draw();
  });

  if (remove) {
    remove.addEventListener("click", async () => {
      remove.disabled = true;
      try {
        await post("/api/me/photo/remove", {});
        location.reload();
      } catch (error) {
        showError(error);
        remove.disabled = false;
      }
    });
  }
})();
