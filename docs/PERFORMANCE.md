# Performance baseline

Core Web Vitals could not be measured while writing this change (no browser was
available). Record a baseline **before and after** each release:

1. Open <https://pagespeed.web.dev/> and test, in **Mobile** mode:
   `/`, `/gallery/`, `/door/<id>/`, `/ai-preview/`.
2. Write down LCP, INP, CLS and the Performance score in a table here.
3. Targets: LCP < 2.5 s, INP < 200 ms, CLS < 0.1.

Local alternative: `npx lighthouse https://shiv-shankar-door.onrender.com/ --preset=desktop --view`.

Notes
- Render free web services sleep after inactivity; the first request after a
  sleep can take tens of seconds. Judge LCP on a warm instance and consider a
  paid plan or an uptime ping if cold starts matter to customers.
- Already done in this release: fonts trimmed from 10 to 8 files and preconnected,
  the 270 KB nav logo replaced by a 10 KB WebP (`logo-nav.webp`), favicon 85 KB -> 15 KB,
  one query for the home category grid (10 -> 4 queries in total), reveal animation
  no longer hides content that is already on screen, and `prefers-reduced-motion` is honoured.
