# TraceOn landing page

One page, in English: hero with the "Watch our story" video, the story as a sample scam call, the solution, and the team. Plain HTML, CSS and a little TypeScript, built with Vite. Needs Node 22+ and pnpm.

```
pnpm install
pnpm dev        # http://localhost:1430
pnpm build      # the finished site, in dist/: upload it to any static host
```

## What to fill in, all in `index.html`
- **Video:** put its address in `data-src` on `<div class="film">`: a file in `public/` (`./story.mp4`) or an embed link (`https://www.youtube-nocookie.com/embed/...`). While it is empty, the button is off and says "Coming soon". The `.poster` image inside the button is the picture shown before play.
- **Team photos:** put a square photo in `src/img/team/` and use it in place of the initials in `#team`. The ones there now are the members' public Facebook pictures.

## Keep it true
- Numbers and claims follow `../tasks/pitch-numbers.md`: no accuracy figure, and TraceOn never blocks a call. The figures on scam losses link to their source.
- The sample call is the one in the app's demo (`STUB_SCRIPT` in `../scam_model/detector.py`), and `src/img/` holds screens of the real app playing it. Take them again if the app's design changes.
- Colours are the TraceOn palette. Headlines use Chakra Petch, the typeface of the TraceOn wordmark.
