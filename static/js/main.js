// ============================================================
// SHIV SHANKAR DOOR — Main JavaScript
// ============================================================

document.addEventListener('DOMContentLoaded', () => {

    // --- Navigation Scroll Effect ---
    const nav = document.getElementById('mainNav');
    if (nav) {
        const onScroll = () => {
            nav.classList.toggle('scrolled', window.scrollY > 30);
        };
        window.addEventListener('scroll', onScroll, { passive: true });
        onScroll();
    }

    // --- Mobile Menu Toggle ---
    const hamburger = document.getElementById('navToggle');
    const mobileMenu = document.getElementById('mobileMenu');
    if (hamburger && mobileMenu) {
        hamburger.addEventListener('click', () => {
            const open = mobileMenu.classList.toggle('open');
            hamburger.classList.toggle('open');
            hamburger.setAttribute('aria-expanded', String(open));
        });
        // Escape closes the menu and returns focus to the button.
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && mobileMenu.classList.contains('open')) {
                mobileMenu.classList.remove('open');
                hamburger.classList.remove('open');
                hamburger.setAttribute('aria-expanded', 'false');
                hamburger.focus();
            }
        });
    }

    // --- Reveal-on-scroll animations ---
    // Only elements BELOW the fold are hidden and animated in. Anything already
    // visible on load is left alone (no hide-then-fade flicker), and people who
    // prefer reduced motion get everything immediately.
    const reveals = document.querySelectorAll('.door-card, .category-card, .section__header, .philosophy-card, .material-card, .ai-how-card, .contact-detail');
    const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (!reduceMotion && 'IntersectionObserver' in window) {
        const observer = new IntersectionObserver((entries) => {
            entries.forEach((entry, i) => {
                if (entry.isIntersecting) {
                    setTimeout(() => entry.target.classList.add('revealed'), i * 60);
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.1 });
        reveals.forEach(el => {
            if (el.getBoundingClientRect().top >= window.innerHeight) {
                el.classList.add('reveal');
                observer.observe(el);
            }
        });
    }

    // --- Messages ---
    // Closing is delegated (no inline onclick, so a strict CSP can be enforced).
    // Success messages fade after 12 s but stay while hovered or focused; errors
    // and warnings stay until dismissed (WCAG 2.2.1 Timing Adjustable).
    document.addEventListener('click', (e) => {
        const closer = e.target.closest('[data-dismiss="message"]');
        if (closer && closer.parentElement) closer.parentElement.remove();
    });
    document.querySelectorAll('.message--success').forEach(msg => {
        let timer;
        const arm = () => {
            timer = setTimeout(() => {
                msg.style.opacity = '0';
                setTimeout(() => msg.remove(), 400);
            }, 12000);
        };
        ['mouseenter', 'focusin'].forEach(ev => msg.addEventListener(ev, () => clearTimeout(timer)));
        ['mouseleave', 'focusout'].forEach(ev => msg.addEventListener(ev, arm));
        arm();
    });

    // --- File upload drag over ---
    const fileUpload = document.getElementById('fileUpload');
    if (fileUpload) {
        fileUpload.addEventListener('dragover', (e) => {
            e.preventDefault();
            fileUpload.style.borderColor = 'var(--gold)';
        });
        fileUpload.addEventListener('dragleave', () => {
            fileUpload.style.borderColor = '';
        });
        fileUpload.addEventListener('drop', (e) => {
            e.preventDefault();
            fileUpload.style.borderColor = '';
        });
    }

});
