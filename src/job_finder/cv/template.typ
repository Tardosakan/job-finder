// The tailored CV: one plain template. A4, one column, no tables, icons or boxes.
// Built-in font only; every text comes from cv.json as a string, never as markup.
#let d = json("cv.json")
#let ink = rgb("#1a1a1a")
#let grey = rgb("#555555")

#set page(paper: "a4", margin: (x: 18mm, y: 16mm))
#set text(font: "Libertinus Serif", size: 10.5pt, fill: ink, lang: d.lang)
#set par(justify: false, leading: 0.55em)
#set list(indent: 0.6em, body-indent: 0.5em, spacing: 0.5em)

#let heading-line(title) = {
  v(1.1em)
  text(size: 11.5pt, weight: "bold", title)
  v(-0.5em)
  line(length: 100%, stroke: 0.5pt + grey)
  v(0.35em)
}

#let entry(left, right, sub: none) = {
  grid(
    columns: (1fr, auto),
    column-gutter: 1em,
    text(weight: "bold", left), text(fill: grey, right),
  )
  if sub != none and sub != "" { v(-0.45em); text(fill: grey, style: "italic", sub) }
}

#align(center)[
  #text(size: 22pt, weight: "bold", d.name)
  #if d.contact.len() > 0 [
    #v(-0.3em)
    #text(fill: grey, d.contact.join("  ·  "))
  ]
]

#for s in d.order {
  heading-line(d.headings.at(s))
  if s == "summary" {
    d.summary
  } else if s == "experience" {
    for j in d.experience {
      block(breakable: false, {
        entry(j.title, j.span, sub: j.employer)
        if j.bullets.len() > 0 { v(0.2em); list(..j.bullets.map(b => [#b])) }
      })
      v(0.4em)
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
    d.skills.map(k => if k.level == "" { k.name } else { k.name + " (" + k.level + ")" }).join(", ")
  } else if s == "education" {
    for e in d.education {
      block(breakable: false, entry(e.school, e.span, sub: e.degree))
      v(0.3em)
    }
  } else if s == "languages" {
    d.languages.map(x => if x.level == "" { x.language } else { x.language + " – " + x.level }).join(", ")
  } else if s == "qualifications" {
    for q in d.qualifications {
      list(if q.detail == "" { q.name } else { q.name + " (" + q.detail + ")" })
    }
  }
}
