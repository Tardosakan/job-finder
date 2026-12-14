# The Expected salary row: net first, KSH always, plain notes — design (short)

Approved 2026-12-15. Follows `docs/plan-net-salary.md` and `docs/plan-pay-estimate.md`.

**Intent:** the author reads the net first; the gross (what Copy copies) is smaller; a KSH
reference line is always there when the job has a code, so the ask can be judged; the
note says plainly where the ask came from.

**Layout** (web Apply and Android Apply, the salary answer only):

```
≈ 770 000 Ft nettó/hó                                   big (headline)
1 000 000 Ft bruttó/hó                                  small (value, what Copy copies)
Hasonló hirdetésekben a bérek általában magasabbak a KSH-átlagnál (5 hirdetés)   note
KSH 2025, rendszergazda: 937 570 Ft (30 év alatt: 711 002 Ft)                    reference
```

**Notes** (UI language):

| When | hu | en |
|---|---|---|
| similar, ask above the KSH average | Hasonló hirdetésekben a bérek általában magasabbak a KSH-átlagnál ({n} hirdetés) | Similar ads usually pay more than the KSH average ({n} ads) |
| similar, ask under 85 % of it | … általában alacsonyabbak a KSH-átlagnál ({n} hirdetés) | Similar ads usually pay less than the KSH average ({n} ads) |
| similar, between (or no KSH) | Hasonló hirdetések alapján ({n} hirdetés) | Based on similar ads ({n} ads) |
| KSH | Pályakezdő becslés a KSH-átlagból | Entry-level estimate from the KSH average |
| own range | A hirdetésben megadott bér alapján | From the pay this ad states |

**Reference:** `KSH {year}, {job}: {monthly} Ft` plus ` (30 év alatt: {under_30} Ft)` /
` (under 30: … Ft)` when published; shown whatever the ask's source, only with a list
job that has a code and a KSH figure; in suggest and fixed mode alike.

**Approaches:** two new kit-field strings (`headline`, `reference`) sent by the server
and drawn by web and Android (picked); folding them into `note` (no app change, but no
big/small layout); the app computing them (duplicates the tax logic).

**Non-goals:** other answers' layout; changing what Copy copies.

**Left to the builder:** sizes/styles within the existing type scale; field names.
