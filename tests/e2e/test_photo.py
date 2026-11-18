"""The CV photo on Me: pick a picture, drag it in the round frame, use it (as Android)."""

import struct
import zlib
from pathlib import Path

from playwright.sync_api import Page, expect


def _chunk(kind: bytes, data: bytes) -> bytes:
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))


def _wide_png(tmp_path: Path) -> Path:
    """A 1200 x 600 picture, red left and blue right: far from square, so the frame can
    move sideways. Written by hand (no image library in the project)."""
    width, height = 1200, 600
    row = (
        b"\x00"
        + bytes((200, 40, 40)) * (width // 2)
        + bytes((40, 40, 200)) * (width // 2)
    )
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(row * height))
        + _chunk(b"IEND", b"")
    )
    path = tmp_path / "wide.png"
    path.write_bytes(png)
    return path


def _pick(phone: Page, tmp_path: Path) -> None:
    phone.goto("/me")
    phone.locator("[data-photo-input]").set_input_files(_wide_png(tmp_path))
    expect(phone.locator("dialog.photo-crop")).to_be_visible()


def test_pick_crop_and_use(phone: Page, tmp_path: Path) -> None:
    _pick(phone, tmp_path)
    canvas = phone.locator("dialog.photo-crop canvas")
    box = canvas.bounding_box()
    assert box is not None
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    phone.mouse.move(x, y)
    phone.mouse.down()
    phone.mouse.move(x + 100, y, steps=5)
    phone.mouse.up()

    phone.get_by_role("button", name="Use photo").click()

    expect(phone.locator("img.me-photo")).to_be_visible()


def test_cancel_keeps_no_photo(phone: Page, tmp_path: Path) -> None:
    posts: list[str] = []
    phone.on("request", lambda r: posts.append(r.url) if r.method == "POST" else None)
    _pick(phone, tmp_path)

    phone.get_by_role("button", name="Cancel").click()

    expect(phone.locator("dialog.photo-crop")).to_be_hidden()
    expect(phone.locator(".me-photo--empty")).to_be_visible()
    assert posts == []


def test_cancel_is_off_while_the_photo_is_sent(phone: Page, tmp_path: Path) -> None:
    held = []
    phone.route("**/api/me/photo", lambda route: held.append(route))
    _pick(phone, tmp_path)

    phone.get_by_role("button", name="Use photo").click()

    expect(phone.get_by_role("button", name="Cancel")).to_be_disabled()
    phone.keyboard.press("Escape")
    expect(phone.locator("dialog.photo-crop")).to_be_visible()
    for _ in range(100):  # the held POST reaches the handler as Playwright pumps events
        if held:
            break
        phone.wait_for_timeout(50)
    held[0].fulfill(status=204)


def test_a_big_picture_is_worked_on_at_most_2048_px(phone: Page) -> None:
    phone.goto("/me")
    assert phone.evaluate("fitSize(4000, 1000, 2048)") == {"width": 2048, "height": 512}
    assert phone.evaluate("fitSize(800, 600, 2048)") == {"width": 800, "height": 600}
    assert phone.evaluate("cropRect(1200, 600, 300, 1, {x: 1000, y: 0})") == {
        "x": 0,
        "y": 0,
        "side": 600,
    }


def test_a_picture_the_phone_cannot_encode_says_so(phone: Page, tmp_path: Path) -> None:
    # toBlob gives null when the browser can't make the JPEG (out of memory): that is
    # the picture's problem, not "can't reach the Asus".
    phone.add_init_script(
        "HTMLCanvasElement.prototype.toBlob = function (done) { done(null); };"
    )
    _pick(phone, tmp_path)
    phone.get_by_role("button", name="Use").click()
    message = phone.locator("[data-photo-message]")
    expect(message).to_have_text("This picture can't be saved. Try another one.")
