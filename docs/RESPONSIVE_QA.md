# Responsive QA checklist

The CSS changes in this release are defensive (no sideways scroll, 16 px form
fields on phones, 44 px tap targets, safe grids at 320-400 px). They could NOT
be checked visually while writing them, so please do this pass before merging:

Chrome DevTools -> Toggle device toolbar (Ctrl+Shift+M). Test each width in
portrait, with the page scrolled all the way down. Take one screenshot per page.

| Width | Device to pick            |
|-------|---------------------------|
| 320   | iPhone SE (1st gen) / custom |
| 375   | iPhone SE / 12 mini       |
| 390   | iPhone 14                 |
| 430   | iPhone 14 Pro Max         |
| 768   | iPad Mini                 |
| 1366  | Laptop                    |
| 1920  | Desktop                   |

Pages: `/`, `/gallery/`, `/gallery/?category=main_entrance`, `/door/<id>/`,
`/ai-preview/`, `/about/`, `/contact/`, `/dashboard/login/`, and (signed in)
`/dashboard/`, `/dashboard/products/`, `/dashboard/inquiries/`.

For every page confirm:
- [ ] No horizontal scrollbar (also try: DevTools console `document.documentElement.scrollWidth > innerWidth` must be `false`).
- [ ] Nav hamburger opens, links are tappable, menu closes on selection.
- [ ] Text is not clipped, and buttons do not wrap awkwardly.
- [ ] Door cards: image, name, price all visible at 320 px (1 column) and 401-640 px (2 columns).
- [ ] Forms: tapping a field does not zoom the page; keyboard does not cover the submit button.
- [ ] AI preview: the rectangle can be drawn with a finger.
- [ ] Gold text on light backgrounds is readable (it is now a darker gold, `--gold-text`).

Note: primary "gold" buttons now use dark text (white on gold was 2.25:1). To
restore white text, change `--btn-gold-text` in `static/css/main.css`, but it will fail WCAG AA.
