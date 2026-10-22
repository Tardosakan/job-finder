# TextField

Material 3 outlined text fields for the CV form, with the label always on the border.

**You provide:** an `<input>`, `<select>` or `<textarea>` with an `id`, its `<label for>`, and optionally a helper line. Put the label after the control inside `.jf-field__box`.

- The label sits on the border and needs the ground behind it: on `surface` nothing to do; inside a `CvEntry` the entry sets `--field-ground`.
- Optional fields say so in the label: "Date of birth (optional)". Required fields don't get an asterisk; everything else is required.
- Errors: `data-invalid` on `.jf-field`, `aria-invalid` on the control, and a helper line that says how to fix it ("Enter a full email address, like anna@example.com."). Check on leaving the field, not on every key.
- Use the right `type` and `autocomplete` (`tel`, `email`, `name`, `address-level2` for town) so the phone offers the right keyboard and autofill.
- Selects get the `expand_more` icon. Language levels: A1 to C2 plus Native, each with its plain name.
- Two short fields may share a row (`jf-form-row`): From/To years, Town/Date of birth.
