# Testers: getting someone onto the app / Tesztelők: így kerül valaki az appba

The iPhone design's Part 5 (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`).
The real address stays out of the repo: it is written `https://asus.<tailnet>.ts.net` here.

## The author's steps (Asus, `/srv/job-finder`)

1. **Share the Asus, not the tailnet.** Tailscale admin console → Machines → `asus` →
   Share → the tester's email. They accept the invite in their own Tailscale account.
   (Machine sharing was checked in Part 0: `Tailscale-User-Login` arrives for a
   shared-in user.)
2. **Make the account**, once they have accepted (their login is the email they use in
   Tailscale):

   ```bash
   uv run job-finder account add <name> --login <their Tailscale login>
   ```

   It speaks Hungarian by default (`--language en` for English) and makes no CV after a
   like unless they switch it on. The web unit needs no restart.
3. **The daily AI limit** is $0.50 per account (`JOB_FINDER_AI_DAILY_LIMIT_USD`). Change one
   account's with `uv run job-finder account limit <name> 1.0`, back to the default with
   `--default`. Before more testers: raise `JOB_FINDER_AI_MONTHLY_CAP_USD` in `.env`
   (about $10–15) and restart `job-finder-worker`.
4. **Send them the address** (`https://asus.<tailnet>.ts.net`) in a chat, and the
   tester's steps below.
5. **To remove someone:** stop sharing the machine in the admin console. Their account
   and data stay until removed in the database.

## A tester's steps (English)

1. Install **Tailscale** from the App Store, sign in, and accept the author's share
   invitation. Leave Tailscale on (VPN on) when you use the app.
2. Open the address the author sent you in **Safari** (not another browser: only Safari
   can add it to the Home Screen as an app).
3. **Share → Add to Home Screen → Add.** From now on open "Job Finder" from its icon:
   it runs full screen, like an app.
4. **Me → Settings → Language** if you'd rather have English.
5. **Me → Master CV:** upload your CV as a PDF; check each section, then approve.
6. **Me → Filters** next: where you can work, your level and languages.
   After a CV upload the form fills itself in from it; check it and press "Looks right".
7. **Me → My searches:** pick the jobs you want (up to 15): start typing one
   (e.g. "könyv", "rendszer") and tap it in the list under the box. They are looked up on
   profession.hu in Hungarian and English, and your Feed puts them first. New jobs bring
   ads after the next morning run (ready by 07:00).
8. **Feed:** swipe right for Interested, left for Not for me; tap a card for the details.
   Saved jobs are under the bookmark icon; "Make CV" writes a CV for one job.
9. Tell the author in person what was confusing, slow or broken.

## Tesztelőknek (magyarul)

1. Telepítsd a **Tailscale** appot az App Store-ból, jelentkezz be, és fogadd el a
   szerző megosztási meghívóját. Az app használatakor maradjon bekapcsolva a Tailscale
   (VPN be).
2. Nyisd meg a szerzőtől kapott címet **Safariban** (ne más böngészőben: csak a Safari
   tudja appként a Főképernyőre tenni).
3. **Megosztás → Főképernyőhöz adás → Hozzáadás.** Ezután a „Job Finder” ikonról
   indítsd: teljes képernyőn fut, mint egy app.
4. **Én → Beállítások → Nyelv**, ha angolul szeretnéd.
5. **Én → Fő önéletrajz:** töltsd fel az önéletrajzodat PDF-ben; nézd át minden részét,
   aztán hagyd jóvá.
6. Utána **Én → Szűrők:** hol dolgoznál, milyen szint, milyen nyelvek. Önéletrajz-feltöltés után a szűrők maguktól kitöltődnek belőle; nézd át, és
   nyomd meg: „Rendben van”.
7. **Én → Kereséseim:** válaszd ki, milyen állást keresel (legfeljebb 15-öt): kezdj el
   gépelni egyet (pl. „könyv”, „rendszer”), és koppints rá a mező alatti listában. A
   profession.hu-n magyarul és angolul is keressük őket, és az Ajánlásokban előre
   kerülnek. Az új állások hirdetései a következő reggeli futás után jönnek (7:00-ra).
8. **Ajánlások:** jobbra húzva „Érdekel”, balra „Nem nekem való”; a kártyára koppintva látod a
   részleteket. A mentett állások a könyvjelző ikon alatt vannak; az „Önéletrajz készítése” egy
   állásra szabott önéletrajzot ír.
9. Ami zavaros, lassú vagy hibás volt, azt mondd el személyesen a szerzőnek.
