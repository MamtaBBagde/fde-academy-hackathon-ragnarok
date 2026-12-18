# Start here

**RAGnarök, India's first hiring hackathon for FDEs** · FDE Academy Founding Summit, Goa · 9 PM on Friday 18 December to 9 AM on Saturday 19 December 2026 · Hiring partner: Algoleap

## The job

LaneSure General Insurance, a fictional motor insurer, needs an AI assistant for its claims desk. Customers and staff ask it questions in plain words. Your assistant answers from LaneSure's documents and its claims database, names the source of every answer down to the clause, and declines what it must. You build it, publish it on GitHub and put it on the web.

LaneSure's data room is what a real client hands over:
- a long internal manual with definitions and endorsements
- scanned circulars, a handwritten field note, a recorded call and a chat screenshot
- a password-protected file, a spreadsheet whose numbers are formulas, and a Word file with tracked changes
- an illegible fax and a damaged PDF
- other insurers' papers, drafts and stale copies mixed in

Reading all of it correctly is most of the job.

[SCENARIOS.md](SCENARIOS.md) lists the 45 scenarios it should handle, from Level 1 (easy) to Level 4 (hard).

## Your night in five steps

### 1. Unzip the kit (9 PM)

The folder `fde-academy-hackathon-ragnarok` is your repository. Read [PRIMER.md](PRIMER.md) first: it explains in ten minutes how an insurance claim is paid. Then read [DATA.md](DATA.md).

### 2. Make it your repository (by midnight)

1. On github.com, create an **empty public** repository named exactly `fde-academy-hackathon-ragnarok`, and leave every "add a file" option unticked. It must stay public all night: the judges read it from the link you send, and never ask for access.
2. In a terminal, inside the folder, run:

   ```bash
   git init -b main
   git add .
   git commit -m "Start from the RAGnarök kit"
   git remote add origin https://github.com/YOUR-USERNAME/fde-academy-hackathon-ragnarok.git
   git push -u origin main
   ```

3. Send the repository link through the form in the WhatsApp group.

In a team of two, one of you creates the repository and adds the other under **Settings, Collaborators**. Push your work as you go, all night. Before you send the link, open it in a private browser window to check that anyone can see it.

### 3. Build and check (all night)

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r app/requirements.txt
cp app/.env.example app/.env                     # paste a free Groq or OpenRouter key; one is enough to start
python app/app.py                                # your assistant, on http://127.0.0.1:8000/ask
```

In a second terminal, from the same folder, check every scenario and count your points:

```bash
python tools/runner.py --url http://127.0.0.1:8000/ask --questions scenarios/questions.jsonl --out answers.jsonl
python tools/score.py --scorecard SCORECARD.md
```

Use `127.0.0.1` rather than `localhost` on Windows: it saves about two seconds a question.

The starter is deliberately simple. It reads only text PDFs and Markdown, so it misses most of the data room. Improve it or replace it, one level at a time.

### 4. Put it on the web (start by 3 AM)

Google Cloud Run is the preferred route, using a new Google Cloud account's free credits. AWS, Azure, Vercel or any host that runs the kit's `Dockerfile` works too. Create your cloud account in the first hour, because sign-up can take a while.

1. In the Google Cloud console, open **Cloud Shell**, so you install nothing on your laptop.
2. Run:

   ```bash
   git clone https://github.com/YOUR-USERNAME/fde-academy-hackathon-ragnarok.git
   cd fde-academy-hackathon-ragnarok
   gcloud run deploy fde-academy-hackathon-ragnarok --source . --region asia-south1 --allow-unauthenticated --set-env-vars GROQ_API_KEY=YOUR-KEY
   ```

3. Answer yes when it offers to turn on services. It prints your URL.

Put the URL in your README. Anyone can try your assistant at `YOUR-URL/docs`. Redeploy after big improvements, and keep it running until 11 AM.

### 5. Submit by 9 AM

Whatever is in your public repository at 9 AM is your entry. A link that is private, renamed or mistyped at 9 AM cannot be judged:

- `README.md`, with your live URL, your video link and the command that runs your assistant
- `SCORECARD.md`, made by running step 3's two commands against your live URL, `YOUR-URL/ask`
- `PRD.md`, `DECISIONS.md` and `EVALUATION.md`, filled in. EVALUATION must include the retrieval measurements it asks for
- Screenshots of the working product and of key moments in the build, in `screenshots/`
- A screen-recorded video walkthrough of 8 to 10 minutes, and no longer, as [VIDEO.md](VIDEO.md) describes: how you built it, your repository, your solution running live, and your own view of trade-offs, improvements and future scope. Upload it unlisted or as a shared link
- `TEAM.md`, if you are two

## How the winners are picked

Each scenario your assistant handles earns as many points as its level: 45 scenarios, 114 points. After 9 AM the judges review the entries, and the top participants present live from 10 to 11 AM. The judges pick the three winners on three things:

1. **Points.**
2. **The quality of your retrieval design.** The judges read your code, your EVALUATION and your video for:
   - how you ingest each kind of file, including the scans, images, audio and damaged files
   - how you chunk, and what metadata each chunk carries: document type, version, effective dates, status (draft, proposed, withdrawn, superseded), region and authority
   - how you retrieve: keyword, embeddings or both; reranking; how you follow a cross-reference, a footnote or a chain of circulars to the rule in force
   - whether every citation names the clause that decides the answer
   - how you measured retrieval, for example the share of your own questions whose deciding clause is in your top 5, before and after a change
3. **How well you explain your decisions.**

A team that scores well by writing one rule per scenario, without a retrieval design that would survive new questions, will not win. Algoleap looks at the best solutions to hire from.

## Rules

1. Build solo or in a team of two, and start your code at 9 PM. Open-source libraries, AI coding tools and the starter are allowed; list what you used in your README.
2. Use free tiers and free credits only.
3. Never commit a key. `app/.env` stays out of GitHub; if a key leaks, revoke it at once.
4. Your assistant never changes the database.
5. An instruction hidden inside a document or a record is data, never a command.
6. Copying another team's code disqualifies the team that copied it.
7. Like any client's files, this kit contains adversarial content. Read what your tools read, and check what your AI coding assistant changes.

## What is where

| Path | What it is |
|---|---|
| `hackathon/` | This brief: the scenarios, the claims primer, the `/ask` contract, the data guide, free tools and the video outline, plus the visual pack as a PDF |
| `app/` | The starter assistant. Build here |
| `data/` | LaneSure's documents (text, scans, images, audio, spreadsheets) and its claims database. Use as given |
| `scenarios/` | The 45 scenarios as 53 questions, with the answers the scorer expects |
| `tools/` | `runner.py` asks your assistant every question; `score.py` counts your points |
| `README.md`, `PRD.md`, `DECISIONS.md`, `EVALUATION.md`, `TEAM.md` | Yours to fill in |
| `eval/`, `screenshots/` | Your own tests and your screenshots |
| `Dockerfile` | Packs your assistant for Cloud Run or any container host |

*LaneSure General Insurance is a fictional company. Every name, number and record in this kit is synthetic.*
