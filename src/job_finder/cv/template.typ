// The tailored CV: A4, one column, no tables, icons or text boxes; one teal accent.
// Lato from fonts/ only; every text comes from cv.json as a string, never as markup.
#let d = json("cv.json")
#let ink = rgb("#1f2328")
#let grey = rgb("#5b6470")
#let accent = rgb("#0f6e6e")
#let rule = rgb("#c9d1d9")

#set page(paper: "a4", margin: (x: 17mm, y: 15mm))
#set text(font: "Lato", size: 10pt, fill: ink, lang: d.lang, kerning: false) // kerned "Te" reads as "T e"
#set par(justify: false, leading: 0.6em)
#set list(indent: 0.4em, body-indent: 0.5em, spacing: 0.55em, marker: text(fill: accent, "•"))

#let heading-line(title) = {
  v(1.0em)
  text(size: 9.5pt, fill: accent, weight: "bold", upper(title))
  v(-0.5em)
  line(length: 100%, stroke: 0.5pt + rule)
  v(0.3em)
}

#let entry(left, right, sub: none) = {
  grid(
    columns: (1fr, auto),
    column-gutter: 1em,
    text(weight: "bold", size: 1.02em, left), text(fill: grey, size: 0.92em, right),
  )
  if sub != none and sub != "" { v(-0.45em); text(fill: accent, sub) }
}

// The label in bold, its level in grey: "SQL (advanced) · Python (intermediate)".
#let inline(items) = items.join([#h(0.4em)·#h(0.4em)])

#let header = [
  #text(size: 25pt, weight: "bold", d.name)
  #if d.headline != "" [
    \ #v(-0.25em) #text(size: 12.5pt, fill: accent, weight: "bold", d.headline)
  ]
  #if d.contact.len() > 0 [
    \ #v(0.15em) #text(fill: grey, size: 0.95em, d.contact.join("   ·   "))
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

#for s in d.order {
  heading-line(d.headings.at(s))
  if s == "summary" {
    d.summary
  } else if s == "experience" {
    for j in d.experience {
      block(breakable: false, {
        entry(j.title, j.span, sub: j.employer)
        if j.bullets.len() > 0 { v(0.15em); list(..j.bullets.map(b => [#b])) }
      })
      v(0.5em)
    }
  } else if s == "projects" {
    for p in d.projects {
      block(breakable: false, {
        entry(p.name, p.span, sub: p.tools)
        if p.description != "" { parbreak(); p.description }
      })
      v(0.4em)
    }
  } else if s == "skills" {
    inline(d.skills.map(k => if k.level == "" { strong(k.name) } else {
      [#strong(k.name) #text(fill: grey, "(" + k.level + ")")]
    }))
  } else if s == "education" {
    for e in d.education {
      block(breakable: false, entry(e.school, e.span, sub: e.degree))
      v(0.3em)
    }
  } else if s == "languages" {
    inline(d.languages.map(x => if x.level == "" { strong(x.language) } else {
      [#strong(x.language) #text(fill: grey, "– " + x.level)]
    }))
  } else if s == "qualifications" {
    for q in d.qualifications {
      list(if q.detail == "" { q.name } else { q.name + " (" + q.detail + ")" })
    }
  }
}
