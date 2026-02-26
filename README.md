# ReadQuest: AI read-aloud reading tutor

A kids' reading app. A Rive mascot listens while a child reads aloud, and gives word-level feedback on each sentence a moment after the child stops. Stories are generated to be **decodable at the child's phonics level**, meaning made only of letter-sound patterns the child has been taught. A per-sound mastery model moves the child along a quest-style progress map.

| Layer | Tech |
|---|---|
| App | Flutter (Riverpod, go_router, `record`), Rive mascots (data binding) |
| API | FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic v2 |
| Speech | Whisper with word-level timestamps: local `faster-whisper`, or the OpenAI API |
| Stories | OpenAI structured outputs, versioned prompt templates, automated readability evals |
| Data | PostgreSQL |

```mermaid
flowchart LR
    subgraph App[Flutter app]
        MIC[Mic + on-device endpointer] --> UP[POST utterance WAV]
        RIVE[Rive mascot<br/>mood state]
        MAP[Progress map]
    end
    subgraph API[FastAPI]
        UP --> ASR[Transcriber<br/>fake · faster-whisper · OpenAI]
        ASR -->|words + timestamps| ALIGN[Align to page text<br/>weighted Levenshtein + Double Metaphone]
        ALIGN --> MISC[Miscue classifier<br/>running-record kinds]
        MISC --> DB[(PostgreSQL)]
        GEN[Story pipeline<br/>prompt → LLM → validate → repair → fallback] --> DB
        DB --> BKT[BKT mastery per GPC] --> MAP
    end
    MISC -->|word results + Server-Timing| RIVE
```

## What's real here and what isn't

I built this as a portfolio project with **no API keys**. Code that talks to paid APIs (OpenAI Whisper, OpenAI chat, OpenAI moderation) is written against the current SDK, but it has **never been called**. Every external dependency sits behind an interface with an offline fake, so the rest of the system runs and is tested end to end.

| Part | Status |
|---|---|
| Miscue alignment and classification, decodability checker, BKT, story validator, eval harness | Run and unit-tested (`pytest`) |
| FastAPI endpoints, Postgres schema, migrations, repeat-session view | Run and tested against real Postgres (`pytest`, `alembic check`); Docker image builds and serves |
| Local Whisper adapter (`faster-whisper`) | Written; needs `uv sync --extra local-asr` and a model download |
| OpenAI adapters (Whisper, structured-output stories, moderation) | Written to the SDK; untested without a key |
| Flutter app | Checked by `flutter analyze` and `flutter test` in CI. Not run on a device. |
| "Repeat sessions went up X%" | **Not claimed.** The measurement is built (randomized flag, events, SQL view), but no real users have used it. |

## Quick start

### API

```bash
docker compose up --build          # Postgres + API on :8000 (offline fakes)
open http://localhost:8000/docs    # OpenAPI UI
```

Or run it locally with [uv](https://docs.astral.sh/uv/):

```bash
docker compose up -d db
cd api
uv sync
uv run alembic upgrade head && uv run python -m readquest.db.seed
uv run uvicorn readquest.main:app --reload
```

### App

```bash
cd app
./tool/bootstrap.sh                # flutter create for ios/android/macos + mic permissions
flutter run -d macos --dart-define=API_BASE_URL=http://localhost:8000
# Android emulator: --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

### Turning on the real models

| `READQUEST_PROVIDER` | Speech | Stories | Needs |
|---|---|---|---|
| `fake` (default) | Echoes the page text with synthetic timings | Seed stories | nothing |
| `local` | `faster-whisper` (`distil-small.en`) | Seed stories | `uv sync --extra local-asr` |
| `openai` | OpenAI Whisper (`verbose_json`, word timestamps) | OpenAI structured outputs | `OPENAI_API_KEY` |

You can mix providers with `READQUEST_ASR_PROVIDER` and `READQUEST_LLM_PROVIDER`, for example local speech with OpenAI stories. All settings are listed in [`api/.env.example`](api/.env.example).

## 1. Listening: miscues from word timestamps

The app records one sentence at a time. An on-device energy endpointer ([`endpointer.dart`](app/lib/audio/endpointer.dart)) adapts to room noise and decides when the child has finished speaking. The app then uploads a 16 kHz mono WAV. The server:

1. transcribes it with word-level timestamps ([`asr/`](api/src/readquest/asr));
2. aligns the heard words to the page text with a weighted Levenshtein distance, where a substitution between words that sound alike (Double Metaphone) costs less, so `cap` for `cat` lines up as one substitution instead of shifting the alignment ([`align.py`](api/src/readquest/scoring/align.py));
3. classifies each word the way a teacher's *running record* would ([`miscues.py`](api/src/readquest/scoring/miscues.py)):

| Kind | Detected from | Counts as error? |
|---|---|---|
| substitution | aligned to a different word (homophones like *to*/*two* count as correct) | yes |
| omission | expected word with nothing aligned | yes |
| insertion | extra word | no |
| repetition | extra word that repeats a nearby page word | no |
| self-correction | attempt(s) such as `ca… cap… cat` followed by the right word | no |
| hesitation | gap between word timestamps ≥ 3 s | no |

**About "under 1 s".** The budget runs from the moment the child stops talking to the moment feedback is on screen. Alignment and scoring take well under 1 ms per sentence; a test fails CI if they exceed 50 ms. The rest of the budget is the upload and Whisper itself. That's why the local `faster-whisper` backend uses greedy decoding on a small English model, and why audio goes up one sentence at a time. Every response carries a `Server-Timing: asr;dur=…, score;dur=…, total;dur=…` header, and the app logs the end-to-end `feedback_ms`, so the claim can be checked on real hardware. The ASR call deliberately does **not** pass the target sentence as a Whisper prompt, because that would bias Whisper toward hearing the correct words.

The mascot reacts with the Charmotion rig's `mood` input: listening → thinking → happy. On a miscue it shows *attention* ("let's look at that one"), never *sad* ([`mascot_mood.dart`](app/lib/mascot/mascot_mood.dart)).

## 2. Decodable, personalized stories

**Phonics scope and sequence.** [`curriculum.yaml`](api/src/readquest/phonics/curriculum.yaml) is a 20-level systematic-phonics sequence written for this project: CVC, double letters, digraphs, suffixes, magic-e and open syllables, vowel teams, r-controlled vowels, diphthongs, soft c/g, silent letters, and common endings. Each level lists the **grapheme–phoneme correspondences (GPCs)** it introduces and a few heart (sight) words.

**Decodability checker.** [`decodability.py`](api/src/readquest/phonics/decodability.py) uses the CMU Pronouncing Dictionary to split each word into graphemes that line up with its phonemes, using only GPCs taught so far. Split digraphs (`a_e`), schwa reduction and doubled consonants in the middle of a word are handled. The checker also reports *which* GPCs a word exercises, and mastery tracking uses that.

**Pipeline** ([`generator.py`](api/src/readquest/stories/generator.py)):

```
child level + weakest GPCs (BKT) + name + interests
  → versioned Jinja prompt (prompts/v1/)
  → LLM with a strict JSON schema (title, pages, sentences)
  → validator: ≥95% decodable or sight words · each target GPC ≥2× ·
               length band · sentence length · syllables · safety
  → on failure: repair prompt that quotes the validator's failures (up to 3 tries)
  → still failing: hand-written seed story for the level (status=fallback)
```

The validator report, including type/token ratio and Flesch-Kincaid grade (reported only, since FK is a poor fit for decodable text), is stored with every story.

**Evals.** `uv run python -m readquest.evals` runs the golden set in [`golden.yaml`](api/src/readquest/evals/golden.yaml). Stories that should pass must pass, and stories built to fail must fail on the intended gate. The harness writes [`reports/evals.md`](api/reports/evals.md) and gates CI. Run it with `--provider openai` to generate live and report pass rate and repair attempts.

## 3. Sessions, mastery and the progress map

**Data model** ([`models.py`](api/src/readquest/db/models.py)):

```
guardians ─< children ─< reading_sessions ─< utterances ─< word_results
               │  └──< gpc_mastery >── gpcs >── phonics_levels ─< sight_words
               ├──< stories (child-specific; NULL child = seed)
               ├──< feature_flags
               └──< app_events
view: v_repeat_session_rate
```

* **Mastery.** Bayesian Knowledge Tracing per GPC ([`bkt.py`](api/src/readquest/mastery/bkt.py)) with fixed, documented parameters. When a session completes, each word result updates the GPCs in that word. If a sentence was retried, only the latest attempt counts. A level is mastered when every GPC it introduces has P(known) ≥ 0.85 over at least 8 attempts.
* **Progress map.** `GET /v1/children/{id}/progress-map` returns one node per level (completed/current/locked), the best stars per story, the current level's mastery, total stars and the streak. The app draws it as a winding quest path with the mascot on the current island.
* **Measuring repeat sessions.** Each new child is assigned to the `progress_map` arm or the plain-home control arm by a deterministic hash. The app logs events, and the `v_repeat_session_rate` view reports the share of children who start a second session within 7 days, split by arm. It only counts children whose first session is at least 7 days old.

```sql
SELECT * FROM v_repeat_session_rate;
```

**Endpoints** (full contract in [`openapi.json`](openapi.json)): `POST /v1/auth/signup|login` · `GET|POST /v1/children` · `GET|PATCH /v1/children/{id}` · `GET /v1/curriculum/levels` · `POST /v1/children/{id}/stories:generate` · `GET /v1/stories/{id}` · `POST /v1/sessions` · `POST /v1/sessions/{id}/utterances` · `POST /v1/sessions/{id}/complete` · `GET /v1/children/{id}/progress-map` · `GET /v1/children/{id}/mastery` · `POST /v1/events` · `GET /healthz`

## Children's privacy

* Accounts belong to parents or teachers. A child profile holds only a first name or nickname, up to 3 interests, a level and a mascot.
* Audio is processed in memory on the server and deleted on device after upload. Only the transcript and per-word results are stored.
* The story prompt gets the child's nickname and interests and nothing else.

## Development

```bash
cd api
uv run pytest                      # unit + API tests (API tests need Postgres; they skip if it's unreachable)
uv run ruff check . && uv run mypy
uv run alembic check               # models and migrations in sync
uv run python scripts/export_openapi.py   # refresh openapi.json after API changes
```

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs all of the above against a Postgres service. It also runs `flutter analyze`, `flutter test` and the platform bootstrap script.

```
api/
  src/readquest/
    asr/          Transcriber protocol + fake / faster-whisper / OpenAI
    scoring/      alignment + miscue classification
    phonics/      curriculum.yaml + decodability checker
    stories/      prompts/, LLM adapters, validator, generator, seeds, safety
    mastery/      Bayesian Knowledge Tracing
    evals/        golden set + harness
    api/          routes, schemas, auth deps
    db/           models, session, seed
  migrations/     Alembic (schema + repeat-session view)
app/
  lib/audio/      endpointer (VAD) + recorder
  lib/mascot/     Rive mascot + mood mapping
  lib/features/   auth, children, home (progress map), reader
  tool/bootstrap.sh
```

## Credits

* Mascots **Owly, Kiko and Gummo** by [Charmotion](https://charmotion.app), CC BY 4.0. See [`app/assets/rive/ATTRIBUTION.md`](app/assets/rive/ATTRIBUTION.md).
* Pronunciations from the [CMU Pronouncing Dictionary](http://www.speech.cs.cmu.edu/cgi-bin/cmudict) via the `cmudict` package.

MIT licensed (code). Mascot artwork is under its own license.

---

*ReadQuest was originally built in February 2026; that repository was lost, and this is a reconstruction of it.*
