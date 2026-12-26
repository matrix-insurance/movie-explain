# Drama & Cinema Junction: automatic movie/show breakdown pipeline

## Visual style: Swiss Motion Graphics
Hook/stat/verdict cards aur poster frame ab **Swiss Motion Graphics** (International Typographic
Style) ki grammar mein bante hain - 12-column grid, bas EK signal color (red), flush-left giant
numerals (rating), grid rules, aur snap/wipe-in motion (fade nahi). Poster/backdrop ek "spread" mein
dikhti hai: left column par chhota caption + signal rule, right column par asal TMDB image - yeh
Lemo-Opuscar library ke 99 styles mein se is channel (text-heavy movie buzz/verdict content) ke
liye best fit tha. Thumbnail bhi isi grid grammar se banta hai: giant rating number + bold title +
poster crop, ek designed layout, plain stroked-text wale purane style ki jagah.

Har video khud trending movie/show chunta hai (TMDB se), Gemini se spoiler-light script likhta hai, Gemini/edge-tts
se English awaaz banata hai, aur visuals **sirf usi title ki apni official TMDB images** se banata hai - poster,
backdrop/scene stills, aur cast ki official photos. Koi generic/unrelated stock image ya video kahin bhi use nahi
hoti - har cheez jo screen par dikhti hai wahi movie/show ki apni art hai. Phir Zernio ke zariye YouTube par
**PRIVATE** upload hoti hai, scheduled taake aap release se pehle check kar sakein. Is mein Claude ke credits
nahi lagte - sab kuch GitHub Actions par khud chalta hai.

## Yeh pipeline jaan-boojh kar asal film/show ki footage use NAHI karti
Kisi bhi movie ya series ke scenes nikal kar (chahe YouTube se ho ya kahin aur se) use karna copyright issue hai -
channel badalne ya "creative compilation" kehne se yeh khatam nahi hota, aur YouTube ka Content ID aise clips ko
pakad leta hai. Is liye yeh design jaan-boojh kar alag hai:
- **Sirf TMDB ki official poster/backdrop/cast images** use hoti hain - wahi images jo entertainment news sites aur
  review channels har roz legally use karte hain. Har image usi title ki apni hoti hai, kabhi koi unrelated/generic
  stock photo ya video nahi.
- **Koi trailer download nahi hota**, koi scene extraction nahi.
- Script sirf TMDB ke official synopsis/cast/rating se likha jata hai, apne alfaz mein, pehle act se aage spoiler
  nahi deta.
- Yeh format (poster + narration + hype) wahi hai jo bade "movie buzz" / "should you watch this" channels use
  karte hain - aur yeh scale bhi hota hai kyunki kisi bhi footage download ki zaroorat nahi.

**Risk zero nahi hai** (koi bhi automated content pipeline ka nahi hota), lekin yahan koi movie/show footage ya
trailer kabhi download nahi hoti, is liye Content ID strike ka practically koi raasta nahi banta.

## Kaise chalta hai
- Khud: har roz subah 8 baje (Pakistan time) `topics.csv` ka agla `pending` title bana deta hai.
- Har Mon/Thu shaam 7 baje: TMDB se is hafte ki trending movies/shows khud dhoond kar `topics.csv` mein daal deta hai
  (sirf wahi jo kam az kam {MIN_VOTE_COUNT} logon ne rate ki ho - random/obscure titles skip ho jate hain).
- Manual: GitHub > Actions > **Make video** > Run workflow (topic khali chhorein, ya `TRENDING`/`SAMPLES`/`DIAGNOSE` likhein).

## Review
- `output/<date>-<title>/REVIEW.md`: script, title, description, YouTube private link
- `facts.md`: TMDB se li gayi facts (spot-check karne ke liye)
- Video download: Actions run > Artifacts > `video` (14 din)

## Secrets (Settings > Secrets and variables > Actions)
`GEMINI_API_KEY`, `TMDB_API_KEY`, `ZERNIO_API_KEY`

- TMDB key free hai: themoviedb.org par account banayein, Settings > API se "API Key (v3 auth)" le lein.

Optional variables: `VOICE` (default `en-US-ChristopherNeural`), `GEMINI_VOICE` (default `Puck`), `GEMINI_MODEL`,
`ZERNIO_YOUTUBE_ACCOUNT_ID`, `MIN_VOTE_COUNT` (default 50), `TRENDING_TAKE` (default 6).

## Music
`assets/music/` mein YouTube Audio Library se download ki hui background music (.mp3) daal dein. Pipeline har
video mein halki awaaz mein ek track laga degi.

## Manually ek specific movie/show add karna
`topics.csv` mein naya row add karein: `id,title,tmdb_id,media_type,pending,,` - `tmdb_id` aur `media_type`
(`movie` ya `tv`) themoviedb.org par uss title ki page ke URL se mil jayenge.

## Only what is trending now
Every day at 7:30 AM (Pakistan) the pipeline pulls TMDB's trending list (today + this week), ranked by popularity, and keeps only NEW titles: movies released in the last ~4 months or coming within 6 weeks, series with an episode in the last ~3 months or one due within a month. Old classics that trend for a holiday or anniversary are skipped (listed in `research/trending-<date>.md`). Before each video, the newest pending title is re-checked: if it has dropped out of TMDB trending or is older than 7 days in the queue, it is marked `stale` and the next one is used.
