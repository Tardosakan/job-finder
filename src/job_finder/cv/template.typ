// The tailored CV, layout B: A4; each section a row, its name in a narrow left column and
// its content on the right (a label per row, so the text still reads top to bottom);
// thin lines between rows; one teal accent, only on section names and the headline.
// No tables, icons or text boxes. Lato from fonts/ only; every text comes from cv.json as
// a string, never as markup.
#let d = json("cv.json")
#let ink = rgb("#1f2328")
#let grey = rgb("#5b6470")
#let accent = rgb("#0f6e6e")
#let rule = rgb("#c9d1d9")

#set page(paper: "a4", margin: (x: 17mm, y: 15mm))
#set text(font: "Lato", size: 10pt, fill: ink, lang: d.lang, kerning: false) // kerned "Te" reads as "T e"
#set par(justify: false, leading: 0.6em)
#set list(indent: 0em, body-indent: 0.5em, spacing: 0.5em, marker: text(fill: grey, "•"))

#let thin-line = line(length: 100%, stroke: 0.5pt + rule)

// One section: its name on the left, its content on the right, a thin line under it.
#let row(title, body) = {
  grid(
    columns: (31mm, 1fr),
    column-gutter: 5mm,
    text(size: 8.5pt, fill: accent, weight: "bold", tracking: 0.08em, upper(title)),
    body,
  )
  v(0.35em)
  thin-line
  v(0.35em)
}

// A job, project or school: the dates in their own column with the place under them;
// the title in bold, the employer (or degree, or tools) under it in grey, then more.
#let entry(span, title, place: "", sub: "", more: none) = block(breakable: false, grid(
  columns: (31mm, 1fr),
  column-gutter: 3mm,
  row-gutter: 0.35em,
  text(fill: grey, size: 0.92em, span), text(weight: "bold", title),
  ..if sub != "" or place != "" {
    // A little air between the title and the employer (the author, 2026-11-10).
    (text(fill: grey, size: 0.92em, place), pad(top: 0.25em, text(fill: grey, sub)))
  },
  ..if more != none { ([], more) },
))

// Side by side, each kept whole on its line: "Linux – haladó   SQL   Python".
#let side-by-side(items) = items.map(i => box(i)).join(h(1.2em))

#let header = [
  #text(size: 25pt, weight: "bold", d.name)
  #if d.headline != "" [
    \ #v(-0.25em) #text(size: 12.5pt, fill: accent, weight: "bold", d.headline)
  ]
  #if d.contact.len() > 0 [
    \ #v(0.15em) #text(fill: grey, size: 0.95em, d.contact.join("   ·   "))
  ]
  #if d.personal != "" [
    \ #text(fill: grey, size: 0.88em, d.personal)
  ]
]

#if d.photo {
  let w = 27mm
  grid(
    columns: (auto, 1fr),
    column-gutter: 7mm,
    align: horizon,
    box(width: w, height: w, radius: 50%, clip: true,
      image(read("photo", encoding: none), width: w, height: w, fit: "cover")),
    header,
  )
} else {
  header
}
#v(0.6em)
#thin-line
#v(0.5em)

#for s in d.order {
  let title = d.headings.at(s)
  if s == "summary" {
    row(title, d.summary)
  } else if s == "experience" {
    row(title, stack(spacing: 0.8em, ..d.experience.map(j => entry(
      j.span, j.title, place: j.place, sub: j.employer,
      more: if j.bullets.len() > 0 { list(..j.bullets.map(b => [#b])) },
    ))))
  } else if s == "projects" {
    row(title, stack(spacing: 0.8em, ..d.projects.map(p => entry(
      p.span, p.name, sub: p.tools,
      more: if p.description != "" or p.href != "" {
        stack(spacing: 0.35em,
          ..if p.description != "" { (p.description,) },
          ..if p.href != "" { (link(p.href, text(fill: accent, p.shown)),) },
        )
      },
    ))))
  } else if s == "portfolio" {
    // Work the person shows: the name in bold, lined up like Nyelvek; the link
    // (clickable) and what it shows on the right.
    row(title, grid(columns: (31mm, 1fr), column-gutter: 3mm, row-gutter: 0.6em,
      ..d.portfolio.map(x => (
        text(weight: "bold", x.name),
        stack(spacing: 0.3em,
          link(x.href, text(fill: accent, x.shown)),
          ..if x.description != "" { (text(fill: grey, x.description),) },
        ),
      )).flatten()))
  } else if s == "skills" {
    row(title, side-by-side(d.skills.map(k => if k.level == "" { k.name } else {
      [#k.name #text(fill: grey, "– " + k.level)]
    })))
  } else if s == "education" {
    row(title, stack(spacing: 0.6em, ..d.education.map(e => entry(
      e.span, e.school, sub: e.degree,
    ))))
  } else if s == "languages" {
    // Two columns: the language in bold, its level in grey lined up with the dates
    // (the author, 2026-11-11, variant D).
    row(title, grid(columns: (31mm, 1fr), column-gutter: 3mm, row-gutter: 0.45em,
      ..d.languages.map(x => (text(weight: "bold", x.language), text(fill: grey, x.level))).flatten()))
  } else if s == "qualifications" {
    row(title, stack(spacing: 0.4em, ..d.qualifications.map(q => if q.detail == "" {
      q.name
    } else {
      [#q.name #text(fill: grey, "– " + q.detail)]
    })))
  }
}
