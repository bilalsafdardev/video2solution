# P3 real cases — sources supplied 2026-12-06

Fifteen sources from Bilal, in the order given. Source files are **not committed**
and **not copied** into the repo; paths are local references. Add
`expected key points` and one `forbidden string` per case before the P3 gate is
called real.

| # | Kind | Source | Status |
|---|------|--------|--------|
| 1 | video | https://www.youtube.com/watch?v=JmR5zS42Bt8 | URL |
| 2 | video | https://www.youtube.com/watch?v=lOqIh3iZy6U | URL |
| 3 | playlist | https://youtube.com/playlist?list=PLdwZyfu3B9tcSIsWzKqQ99lE0ml2v4d0N | URL |
| 4 | video | https://youtu.be/mpALXah_PBg | URL |
| 5 | short | https://youtube.com/shorts/aX7QAfld7hs | URL |
| 6 | file (PDF 1) | `/home/devbilal/Downloads/12 Lessons from 5,000 Hours Building with AI_ Resource Guide.pdf` | local file |
| 7 | file (JSON) | `/home/devbilal/Downloads/Gamma Proposal Generation.json` | local file |
| 8 | file (HTML) | `/home/devbilal/Downloads/How-REA-Works.html` | local file |
| 9 | video | https://youtu.be/Z2aCQ5YKaTU | URL |
| 10 | file (PDF 2) | `/home/devbilal/Downloads/Anthropic Engineer Explains_ The New Way to Use Claude Code.pdf` | local file |
| 11 | short | https://youtube.com/shorts/hZ5QqzbI7mk | URL |
| 12 | file (HTML) | `/home/devbilal/Documents/7_ai_engineering_projects_presentation.html` | local file |
| 13 | file (JSON) | `/home/devbilal/Downloads/UGC Ads Veo & Sora.json` | local file |
| 14 | short | https://youtube.com/shorts/JqBQgq9tLu0 | URL |
| 15 | video | https://www.youtube.com/watch?v=Am-3OVXWNHU | URL |

Notes:

- PDF text will be extracted locally (`markitdown` or `pdftotext`), never fed to
  the model as a raw binary.
- YouTube sources may change or disappear; cache the transcript text for replay.
- `expected_facts` and `forbidden` fields are still needed per case. Without them
  coverage and injection scoring cannot run.
