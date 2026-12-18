# Your video walkthrough

Your video is a screen recording of 8 to 10 minutes, with your voice over it. Ten minutes is a hard cap: the judges stop watching at 10:00, so cut rather than rush. The judges watch it before they read your code. Many judges form their first view of your entry from it, so plan it as carefully as any part of the build.

Tell it in four parts, in this order, starting with how you built the project.

| Part | What it covers | About |
|---|---|---|
| 1 | How you built it | about 2 minutes |
| 2 | A walk through your repository | 1 to 2 minutes |
| 3 | A walk through your solution, live | 3 to 4 minutes |
| 4 | Your own remarks: trade-offs, improvements, future scope | 1 to 2 minutes |

## Part 1. How you built it

Start with the story of your night, not with the finished product.

- **The first hour.** What you read first, what you noticed in the data room, and how you planned the night.
- **Your order of work.** Which levels and scenarios you took on first, and why. Show your commit history (`git log --oneline` or the GitHub commits page) as the timeline.
- **Your AI coding tools.** Which ones you used, what you let them do, and what you checked or corrected in what they wrote. If you found anything in the kit aimed at your tools, say what it was and how you noticed it.
- **The turning points.** Something that broke, a wrong turn you backed out of, or the change that gained the most points. Show screenshots from `screenshots/` if they help.
- **In a team of two:** who built what.

## Part 2. A walk through your repository

Open your GitHub repository and show where everything is.

- The folder layout, and where ingestion, retrieval, access control, the database query and the answer writer live in your code.
- How each kind of file is ingested: text PDFs, scans, images, the recording, Word, Excel and the files that do not open cleanly. Open the code for one of them.
- Your README: the live URL, the command that runs your assistant, and the libraries and tools you used.
- How keys are kept out of the repository.
- Your own tests in `eval/`, and your `SCORECARD.md`.

## Part 3. A walk through your solution, live

Work on your public URL, with the address visible in the browser.

1. **The architecture in one diagram:**
   - ingestion;
   - chunking and the metadata each chunk carries;
   - retrieval and reranking;
   - routing between documents and the database;
   - query safety and access control.
2. **One scenario from each level you reached,** including:
   - one question your assistant declines;
   - one question whose answer comes from a scan, an image or the recording.

   For each, show the sources and point to the clause that decides the answer.
3. **Voice (scenario D9):** ask a question out loud, then let it answer out loud with its source on screen. D9 is judged from this part of the video only.
4. **Your retrieval measurements** from `EVALUATION.md`:
   - recall at 5 on your own questions;
   - one change you measured, before and after;
   - one failure you found and fixed.

## Part 4. Your own remarks

Speak for yourself here, not for the slides.

- **Trade-offs.** Your two or three most important decisions, what you gave up for each, and whether you would make them again.
- **Improvements.** What is weak or unfinished today, and how you would fix it.
- **Future scope.** What you would build with one more week. Then say what it would take to run this for a real insurer: accuracy checks, monitoring, cost, security and review by people.
- **What you learned** during the night.

There is no extra time beyond 10 minutes. Anything that does not fit belongs in your README or EVALUATION.

## Recording it

- **What to record.** Your screen, with your voice. Turning on your camera in a corner is welcome but not required.
- **Make it readable.** Record at 1080p or 720p. Make code and text large enough to read; zoom in on your editor and terminal.
- **Keep keys off screen.** Never show `app/.env` or a key on screen. If a key appears, revoke it and record that part again.
- **Language.** Record in English.
- **Free tools that work.** OBS Studio, Loom, the Xbox Game Bar on Windows (Win + G), QuickTime or the screenshot toolbar on a Mac (Cmd + Shift + 5), or a Google Meet or Zoom recording of yourself presenting.

## Submitting it

1. Upload one video per team by **9 AM**. Choose one of:
   - **unlisted** on YouTube;
   - a Loom link;
   - a Google Drive link set to "Anyone with the link can view".
2. Open the link in a private browser window, to check that someone who is not signed in can watch it.
3. Put the link in the table at the top of your `README.md`, and push.

## What the judges check

- [ ] The video starts with how you built the project.
- [ ] It shows the repository and where each part of the solution lives.
- [ ] It runs the assistant live on the public URL, with citations down to the clause.
- [ ] It includes voice, if you are claiming D9.
- [ ] It ends with your own view of trade-offs, improvements and future scope.
- [ ] It runs 8 to 10 minutes, can be watched without signing in, and is linked from the README.
