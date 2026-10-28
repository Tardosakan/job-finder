// Me → CV → Photo: Edit picks a picture, crops its centre to a square, shrinks it to
// a 600 x 600 JPEG and sends it as base64 in JSON (POSTs must be JSON). Remove goes
// back to no photo. The page reloads to show the stored one.
"use strict";

(() => {
  const SIZE = 600;
  const QUALITY = 0.85;
  const edit = document.querySelector("[data-photo-edit]");
  if (!edit) return;
  const input = document.querySelector("[data-photo-input]");
  const remove = document.querySelector("[data-photo-remove]");
  const message = document.querySelector("[data-photo-message]");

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

  // createImageBitmap turns the picture upright by its EXIF orientation.
  const squareJpeg = async (file) => {
    let bitmap;
    try {
      bitmap = await createImageBitmap(file);
    } catch {
      return null;
    }
    const side = Math.min(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = SIZE;
    canvas.height = SIZE;
    canvas
      .getContext("2d")
      .drawImage(
        bitmap,
        (bitmap.width - side) / 2,
        (bitmap.height - side) / 2,
        side,
        side,
        0,
        0,
        SIZE,
        SIZE,
      );
    bitmap.close();
    return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", QUALITY));
  };

  // A data: URL; the part after the comma is the base64 file.
  const base64Of = (blob) =>
    new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1]);
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(blob);
    });

  edit.addEventListener("click", () => input.click());

  input.addEventListener("change", async () => {
    const file = input.files[0];
    input.value = "";
    if (!file) return;
    message.textContent = "";
    edit.disabled = true;
    try {
      const jpeg = await squareJpeg(file);
      if (!jpeg) {
        message.textContent = jfText("photo_unreadable");
        return;
      }
      await post("/api/me/photo", { data: await base64Of(jpeg) });
      location.reload();
    } catch (error) {
      showError(error);
    } finally {
      edit.disabled = false;
    }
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
